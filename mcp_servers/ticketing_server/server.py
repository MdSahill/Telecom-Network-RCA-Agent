"""
Ticketing System MCP Server for Telecom RCA Agent

Provides incident management and tracking capabilities through MCP protocol.
Supports ticket creation, updates, status tracking, and historical analysis
for telecom network issues and root cause analysis results.
"""

import asyncio
import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from enum import Enum

from fastmcp import FastMCP
from pydantic import BaseModel, Field

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TicketStatus(str, Enum):
    """Ticket status enumeration."""
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"
    REOPENED = "reopened"


class TicketPriority(str, Enum):
    """Ticket priority enumeration."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    EMERGENCY = "emergency"


class TicketCategory(str, Enum):
    """Ticket category enumeration."""
    NETWORK_OUTAGE = "network_outage"
    PERFORMANCE_DEGRADATION = "performance_degradation"
    CONNECTIVITY_ISSUE = "connectivity_issue"
    HARDWARE_FAILURE = "hardware_failure"
    SOFTWARE_BUG = "software_bug"
    CONFIGURATION_ERROR = "configuration_error"
    SECURITY_INCIDENT = "security_incident"
    MAINTENANCE = "maintenance"
    OTHER = "other"


@dataclass
class Ticket:
    """Ticket data model."""
    id: int
    title: str
    description: str
    status: TicketStatus
    priority: TicketPriority
    category: TicketCategory
    reporter: str
    assignee: Optional[str]
    component: Optional[str]
    affected_users: int
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None
    resolution: Optional[str] = None
    tags: List[str] = None
    related_alerts: List[str] = None
    escalation_level: int = 0

    def __post_init__(self):
        if self.tags is None:
            self.tags = []
        if self.related_alerts is None:
            self.related_alerts = []


class TicketDatabase:
    """SQLite database handler for tickets."""

    def __init__(self, db_path: str = "./tickets.db"):
        """Initialize database connection."""
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()

    def _init_database(self):
        """Initialize database schema."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    category TEXT NOT NULL,
                    reporter TEXT NOT NULL,
                    assignee TEXT,
                    component TEXT,
                    affected_users INTEGER DEFAULT 0,
                    created_at TIMESTAMP NOT NULL,
                    updated_at TIMESTAMP NOT NULL,
                    resolved_at TIMESTAMP,
                    resolution TEXT,
                    tags TEXT,
                    related_alerts TEXT,
                    escalation_level INTEGER DEFAULT 0
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS ticket_comments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_id INTEGER NOT NULL,
                    author TEXT NOT NULL,
                    comment TEXT NOT NULL,
                    created_at TIMESTAMP NOT NULL,
                    FOREIGN KEY (ticket_id) REFERENCES tickets (id)
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_tickets_priority ON tickets(priority)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_tickets_category ON tickets(category)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_tickets_created_at ON tickets(created_at)
            """)

        logger.info(f"Database initialized at {self.db_path}")

    def create_ticket(self, ticket_data: Dict[str, Any]) -> int:
        """Create a new ticket."""
        now = datetime.now()

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO tickets (
                    title, description, status, priority, category, reporter,
                    assignee, component, affected_users, created_at, updated_at,
                    tags, related_alerts, escalation_level
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                ticket_data["title"],
                ticket_data["description"],
                ticket_data.get("status", TicketStatus.OPEN.value),
                ticket_data.get("priority", TicketPriority.MEDIUM.value),
                ticket_data.get("category", TicketCategory.OTHER.value),
                ticket_data["reporter"],
                ticket_data.get("assignee"),
                ticket_data.get("component"),
                ticket_data.get("affected_users", 0),
                now.isoformat(),
                now.isoformat(),
                json.dumps(ticket_data.get("tags", [])),
                json.dumps(ticket_data.get("related_alerts", [])),
                ticket_data.get("escalation_level", 0)
            ))

            ticket_id = cursor.lastrowid
            logger.info(f"Created ticket {ticket_id}: {ticket_data['title']}")
            return ticket_id

    def get_ticket(self, ticket_id: int) -> Optional[Dict[str, Any]]:
        """Retrieve a ticket by ID."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
            row = cursor.fetchone()

            if row:
                ticket = dict(row)
                ticket["tags"] = json.loads(ticket["tags"] or "[]")
                ticket["related_alerts"] = json.loads(ticket["related_alerts"] or "[]")
                return ticket

        return None

    def update_ticket(self, ticket_id: int, updates: Dict[str, Any]) -> bool:
        """Update ticket fields."""
        if not updates:
            return False

        set_clauses = []
        values = []

        for field, value in updates.items():
            if field == "tags" or field == "related_alerts":
                value = json.dumps(value)
            set_clauses.append(f"{field} = ?")
            values.append(value)

        # Always update the updated_at timestamp
        set_clauses.append("updated_at = ?")
        values.append(datetime.now().isoformat())

        values.append(ticket_id)

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"UPDATE tickets SET {', '.join(set_clauses)} WHERE id = ?",
                values
            )
            success = cursor.rowcount > 0

        logger.info(f"Updated ticket {ticket_id}: {updates}")
        return success

    def search_tickets(
        self,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        category: Optional[str] = None,
        assignee: Optional[str] = None,
        component: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Search tickets with filters."""
        query = "SELECT * FROM tickets WHERE 1=1"
        params = []

        if status:
            query += " AND status = ?"
            params.append(status)

        if priority:
            query += " AND priority = ?"
            params.append(priority)

        if category:
            query += " AND category = ?"
            params.append(category)

        if assignee:
            query += " AND assignee = ?"
            params.append(assignee)

        if component:
            query += " AND component LIKE ?"
            params.append(f"%{component}%")

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()

            tickets = []
            for row in rows:
                ticket = dict(row)
                ticket["tags"] = json.loads(ticket["tags"] or "[]")
                ticket["related_alerts"] = json.loads(ticket["related_alerts"] or "[]")
                tickets.append(ticket)

            return tickets

    def add_comment(self, ticket_id: int, author: str, comment: str) -> bool:
        """Add a comment to a ticket."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO ticket_comments (ticket_id, author, comment, created_at)
                VALUES (?, ?, ?, ?)
            """, (ticket_id, author, comment, datetime.now().isoformat()))

            success = cursor.rowcount > 0

        if success:
            # Update ticket's updated_at timestamp
            self.update_ticket(ticket_id, {})
            logger.info(f"Added comment to ticket {ticket_id} by {author}")

        return success

    def get_comments(self, ticket_id: int) -> List[Dict[str, Any]]:
        """Get all comments for a ticket."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM ticket_comments
                WHERE ticket_id = ?
                ORDER BY created_at ASC
            """, (ticket_id,))

            return [dict(row) for row in cursor.fetchall()]

    def get_statistics(self, days: int = 30) -> Dict[str, Any]:
        """Get ticket statistics for the specified period."""
        cutoff_date = (datetime.now() - timedelta(days=days)).isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # Total tickets by status
            cursor.execute("""
                SELECT status, COUNT(*) as count
                FROM tickets
                WHERE created_at >= ?
                GROUP BY status
            """, (cutoff_date,))
            status_counts = {row["status"]: row["count"] for row in cursor.fetchall()}

            # Tickets by priority
            cursor.execute("""
                SELECT priority, COUNT(*) as count
                FROM tickets
                WHERE created_at >= ?
                GROUP BY priority
            """, (cutoff_date,))
            priority_counts = {row["priority"]: row["count"] for row in cursor.fetchall()}

            # Tickets by category
            cursor.execute("""
                SELECT category, COUNT(*) as count
                FROM tickets
                WHERE created_at >= ?
                GROUP BY category
                ORDER BY count DESC
            """, (cutoff_date,))
            category_counts = {row["category"]: row["count"] for row in cursor.fetchall()}

            # Resolution statistics
            cursor.execute("""
                SELECT
                    COUNT(CASE WHEN resolved_at IS NOT NULL THEN 1 END) as resolved_count,
                    COUNT(*) as total_count,
                    AVG(CASE WHEN resolved_at IS NOT NULL
                        THEN (julianday(resolved_at) - julianday(created_at)) * 24
                        END) as avg_resolution_hours
                FROM tickets
                WHERE created_at >= ?
            """, (cutoff_date,))
            resolution_stats = cursor.fetchone()

            return {
                "period_days": days,
                "total_tickets": sum(status_counts.values()),
                "status_distribution": status_counts,
                "priority_distribution": priority_counts,
                "category_distribution": category_counts,
                "resolution_stats": {
                    "resolved_count": resolution_stats["resolved_count"] or 0,
                    "total_count": resolution_stats["total_count"] or 0,
                    "resolution_rate": (
                        (resolution_stats["resolved_count"] or 0) /
                        max(resolution_stats["total_count"] or 1, 1) * 100
                    ),
                    "avg_resolution_hours": round(resolution_stats["avg_resolution_hours"] or 0, 2)
                },
                "generated_at": datetime.now().isoformat()
            }


# Initialize database
ticket_db = TicketDatabase()

# Create FastMCP server
mcp = FastMCP("Ticketing System Server")


@mcp.tool()
def create_incident(
    title: str,
    description: str,
    priority: str = "medium",
    category: str = "other",
    component: Optional[str] = None,
    affected_users: int = 0,
    reporter: str = "rca_agent",
    tags: Optional[str] = None,
    related_alerts: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a new incident ticket.

    Args:
        title: Brief title describing the incident
        description: Detailed description of the incident
        priority: Priority level (low, medium, high, critical, emergency)
        category: Incident category (network_outage, performance_degradation, etc.)
        component: Affected network component or system
        affected_users: Number of users impacted
        reporter: Person or system reporting the incident
        tags: Comma-separated list of tags
        related_alerts: Comma-separated list of related alert IDs

    Returns:
        Dictionary containing the created ticket information
    """
    logger.info(f"Creating incident ticket: {title}")

    # Parse tags and alerts
    tag_list = [tag.strip() for tag in (tags or "").split(",") if tag.strip()]
    alert_list = [alert.strip() for alert in (related_alerts or "").split(",") if alert.strip()]

    ticket_data = {
        "title": title,
        "description": description,
        "priority": priority,
        "category": category,
        "component": component,
        "affected_users": affected_users,
        "reporter": reporter,
        "tags": tag_list,
        "related_alerts": alert_list
    }

    try:
        ticket_id = ticket_db.create_ticket(ticket_data)
        created_ticket = ticket_db.get_ticket(ticket_id)

        return {
            "success": True,
            "ticket_id": ticket_id,
            "ticket": created_ticket,
            "message": f"Incident ticket {ticket_id} created successfully"
        }

    except Exception as e:
        logger.error(f"Error creating ticket: {e}")
        return {
            "success": False,
            "error": str(e),
            "message": "Failed to create incident ticket"
        }


@mcp.tool()
def update_ticket_status(
    ticket_id: int,
    status: str,
    assignee: Optional[str] = None,
    resolution: Optional[str] = None,
    comment: Optional[str] = None
) -> Dict[str, Any]:
    """
    Update ticket status and related fields.

    Args:
        ticket_id: ID of the ticket to update
        status: New status (open, in_progress, resolved, closed, reopened)
        assignee: Person assigned to work on the ticket
        resolution: Resolution description (required if status is resolved)
        comment: Additional comment about the status change

    Returns:
        Dictionary containing update result and ticket information
    """
    logger.info(f"Updating ticket {ticket_id} status to {status}")

    try:
        # Check if ticket exists
        existing_ticket = ticket_db.get_ticket(ticket_id)
        if not existing_ticket:
            return {
                "success": False,
                "error": "Ticket not found",
                "message": f"Ticket {ticket_id} does not exist"
            }

        # Prepare updates
        updates = {"status": status}

        if assignee:
            updates["assignee"] = assignee

        if status == "resolved":
            updates["resolved_at"] = datetime.now().isoformat()
            if resolution:
                updates["resolution"] = resolution

        # Update ticket
        success = ticket_db.update_ticket(ticket_id, updates)

        if not success:
            return {
                "success": False,
                "error": "Update failed",
                "message": f"Failed to update ticket {ticket_id}"
            }

        # Add comment if provided
        if comment:
            ticket_db.add_comment(ticket_id, "system", f"Status changed to {status}: {comment}")

        # Get updated ticket
        updated_ticket = ticket_db.get_ticket(ticket_id)

        return {
            "success": True,
            "ticket_id": ticket_id,
            "old_status": existing_ticket["status"],
            "new_status": status,
            "ticket": updated_ticket,
            "message": f"Ticket {ticket_id} status updated to {status}"
        }

    except Exception as e:
        logger.error(f"Error updating ticket {ticket_id}: {e}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to update ticket {ticket_id}"
        }


@mcp.tool()
def search_similar_incidents(
    description: str,
    category: Optional[str] = None,
    component: Optional[str] = None,
    limit: int = 10
) -> Dict[str, Any]:
    """
    Search for similar historical incidents for pattern analysis.

    Args:
        description: Description text to search for similarities
        category: Filter by incident category
        component: Filter by affected component
        limit: Maximum number of results to return

    Returns:
        Dictionary containing similar incidents and analysis
    """
    logger.info(f"Searching for similar incidents: category={category}, component={component}")

    try:
        # Search for potentially similar tickets
        search_filters = {}
        if category:
            search_filters["category"] = category
        if component:
            search_filters["component"] = component

        similar_tickets = ticket_db.search_tickets(limit=limit * 2, **search_filters)

        # Simple similarity scoring based on keyword matching
        # In a real implementation, would use more sophisticated NLP techniques
        description_words = set(description.lower().split())

        scored_tickets = []
        for ticket in similar_tickets:
            ticket_words = set((ticket["title"] + " " + ticket["description"]).lower().split())
            similarity = len(description_words.intersection(ticket_words)) / len(description_words.union(ticket_words))

            if similarity > 0.1:  # Minimum similarity threshold
                scored_tickets.append({
                    "ticket": ticket,
                    "similarity_score": round(similarity, 3),
                    "matching_keywords": list(description_words.intersection(ticket_words))
                })

        # Sort by similarity score
        scored_tickets.sort(key=lambda x: x["similarity_score"], reverse=True)

        # Analyze patterns
        if scored_tickets:
            common_resolutions = {}
            resolution_times = []

            for item in scored_tickets[:5]:  # Top 5 similar tickets
                ticket = item["ticket"]
                if ticket["resolution"]:
                    resolution = ticket["resolution"][:100]  # First 100 chars
                    common_resolutions[resolution] = common_resolutions.get(resolution, 0) + 1

                if ticket["resolved_at"] and ticket["created_at"]:
                    created = datetime.fromisoformat(ticket["created_at"])
                    resolved = datetime.fromisoformat(ticket["resolved_at"])
                    resolution_time = (resolved - created).total_seconds() / 3600  # Hours
                    resolution_times.append(resolution_time)

            avg_resolution_time = sum(resolution_times) / len(resolution_times) if resolution_times else 0

            pattern_analysis = {
                "total_similar": len(scored_tickets),
                "avg_resolution_time_hours": round(avg_resolution_time, 1),
                "common_resolutions": dict(sorted(common_resolutions.items(), key=lambda x: x[1], reverse=True)[:3]),
                "trend_analysis": "Similar incidents occur regularly" if len(scored_tickets) > 3 else "Rare incident type"
            }
        else:
            pattern_analysis = {
                "total_similar": 0,
                "message": "No similar incidents found in historical data"
            }

        return {
            "search_query": {
                "description": description[:100],
                "category": category,
                "component": component
            },
            "similar_incidents": scored_tickets[:limit],
            "pattern_analysis": pattern_analysis,
            "search_timestamp": datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Error searching similar incidents: {e}")
        return {
            "success": False,
            "error": str(e),
            "message": "Failed to search for similar incidents"
        }


@mcp.tool()
def get_ticket_details(ticket_id: int) -> Dict[str, Any]:
    """
    Get detailed information about a specific ticket including comments.

    Args:
        ticket_id: ID of the ticket to retrieve

    Returns:
        Dictionary containing complete ticket information
    """
    logger.info(f"Retrieving details for ticket {ticket_id}")

    try:
        ticket = ticket_db.get_ticket(ticket_id)
        if not ticket:
            return {
                "success": False,
                "error": "Ticket not found",
                "message": f"Ticket {ticket_id} does not exist"
            }

        comments = ticket_db.get_comments(ticket_id)

        return {
            "success": True,
            "ticket": ticket,
            "comments": comments,
            "comment_count": len(comments),
            "retrieved_at": datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Error retrieving ticket {ticket_id}: {e}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to retrieve ticket {ticket_id}"
        }


@mcp.tool()
def add_ticket_comment(
    ticket_id: int,
    comment: str,
    author: str = "rca_agent"
) -> Dict[str, Any]:
    """
    Add a comment to an existing ticket.

    Args:
        ticket_id: ID of the ticket to comment on
        comment: Comment text to add
        author: Author of the comment

    Returns:
        Dictionary containing operation result
    """
    logger.info(f"Adding comment to ticket {ticket_id}")

    try:
        # Check if ticket exists
        if not ticket_db.get_ticket(ticket_id):
            return {
                "success": False,
                "error": "Ticket not found",
                "message": f"Ticket {ticket_id} does not exist"
            }

        success = ticket_db.add_comment(ticket_id, author, comment)

        if success:
            return {
                "success": True,
                "ticket_id": ticket_id,
                "message": f"Comment added to ticket {ticket_id}"
            }
        else:
            return {
                "success": False,
                "error": "Database error",
                "message": f"Failed to add comment to ticket {ticket_id}"
            }

    except Exception as e:
        logger.error(f"Error adding comment to ticket {ticket_id}: {e}")
        return {
            "success": False,
            "error": str(e),
            "message": f"Failed to add comment to ticket {ticket_id}"
        }


@mcp.tool()
def get_incident_statistics(days: int = 30) -> Dict[str, Any]:
    """
    Get incident statistics and trends for the specified period.

    Args:
        days: Number of days to analyze (default: 30)

    Returns:
        Dictionary containing comprehensive incident statistics
    """
    logger.info(f"Generating incident statistics for {days} days")

    try:
        stats = ticket_db.get_statistics(days)

        # Add additional insights
        stats["insights"] = []

        # Analyze resolution rate
        resolution_rate = stats["resolution_stats"]["resolution_rate"]
        if resolution_rate < 80:
            stats["insights"].append("Low resolution rate indicates potential process issues")
        elif resolution_rate > 95:
            stats["insights"].append("Excellent resolution rate indicates effective incident management")

        # Analyze resolution time
        avg_hours = stats["resolution_stats"]["avg_resolution_hours"]
        if avg_hours > 48:
            stats["insights"].append("High average resolution time may indicate resource constraints")
        elif avg_hours < 4:
            stats["insights"].append("Quick resolution times suggest efficient troubleshooting")

        # Priority distribution insights
        priority_dist = stats["priority_distribution"]
        critical_count = priority_dist.get("critical", 0) + priority_dist.get("emergency", 0)
        total_count = stats["total_tickets"]

        if critical_count > 0 and total_count > 0:
            critical_rate = (critical_count / total_count) * 100
            if critical_rate > 20:
                stats["insights"].append(f"High critical incident rate ({critical_rate:.1f}%) needs attention")

        return stats

    except Exception as e:
        logger.error(f"Error generating statistics: {e}")
        return {
            "success": False,
            "error": str(e),
            "message": "Failed to generate incident statistics"
        }


async def main():
    """Main function to run the MCP server."""
    logger.info("Starting Ticketing System MCP Server...")

    try:
        # Initialize with some sample data if database is empty
        sample_tickets = ticket_db.search_tickets(limit=1)
        if not sample_tickets:
            logger.info("Initializing with sample incident data...")

            # Create sample incidents
            sample_incidents = [
                {
                    "title": "RRC Connection Failure in SF Downtown",
                    "description": "Multiple UEs unable to establish RRC connection in downtown SF area. Affecting approximately 500 users.",
                    "priority": "high",
                    "category": "connectivity_issue",
                    "component": "gNB_SF_001",
                    "affected_users": 500,
                    "reporter": "monitoring_system",
                    "tags": ["rrc", "connection_failure", "downtown"],
                    "related_alerts": ["ALM_001", "ALM_007"]
                },
                {
                    "title": "Core Network AMF Service Degradation",
                    "description": "AMF service showing high latency and occasional failures. Registration success rate dropped to 92%.",
                    "priority": "critical",
                    "category": "performance_degradation",
                    "component": "AMF_US_WEST_001",
                    "affected_users": 1200,
                    "reporter": "noc_operator",
                    "tags": ["amf", "latency", "registration"],
                    "related_alerts": ["ALM_003", "ALM_004"]
                }
            ]

            for incident in sample_incidents:
                ticket_db.create_ticket(incident)

        # Run the server
        await mcp.run(transport="stdio")

    except Exception as e:
        logger.error(f"Server error: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())