"""
Network Topology MCP Server for Telecom RCA Agent

Provides network topology information and impact analysis through MCP protocol.
Supports topology queries, dependency analysis, failure impact assessment,
and network path analysis for telecom RCA workflows.
"""

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from fastmcp import FastMCP
from pydantic import BaseModel, Field

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Topology data file path
TOPOLOGY_DATA_FILE = Path(__file__).parent.parent.parent / "data" / "synthetic" / "network_topology.json"


class NetworkTopology:
    """Network topology data handler and analyzer."""

    def __init__(self, data_file: Path = TOPOLOGY_DATA_FILE):
        """Initialize with topology data file."""
        self.data_file = data_file
        self._load_topology_data()

    def _load_topology_data(self):
        """Load network topology data from JSON file."""
        try:
            if self.data_file.exists():
                with open(self.data_file, 'r') as f:
                    self.topology_data = json.load(f)["network_topology"]
                logger.info("Loaded network topology data")
            else:
                logger.warning(f"Topology data file not found: {self.data_file}")
                self.topology_data = {"regions": {}, "failure_scenarios": {}}
        except Exception as e:
            logger.error(f"Error loading topology data: {e}")
            self.topology_data = {"regions": {}, "failure_scenarios": {}}

    def get_network_overview(self, region: Optional[str] = None) -> Dict[str, Any]:
        """Get network topology overview for a region or entire network."""
        logger.info(f"Getting network overview for region: {region or 'all'}")

        if region:
            if region not in self.topology_data.get("regions", {}):
                return {
                    "error": f"Region {region} not found",
                    "available_regions": list(self.topology_data.get("regions", {}).keys())
                }

            region_data = self.topology_data["regions"][region]
            overview = {
                "region": region,
                "region_info": {
                    "name": region_data.get("name"),
                    "coordinates": region_data.get("coordinates")
                },
                "core_network": self._summarize_core_network(region_data.get("core_network", {})),
                "access_network": self._summarize_access_network(region_data.get("access_network", {})),
                "transport_network": self._summarize_transport_network(region_data.get("transport_network", {})),
                "query_timestamp": datetime.now().isoformat()
            }
        else:
            # Network-wide overview
            regions = self.topology_data.get("regions", {})
            total_stats = self._aggregate_network_stats(regions)

            overview = {
                "network_wide": True,
                "total_regions": len(regions),
                "regions": list(regions.keys()),
                "aggregate_stats": total_stats,
                "inter_region_links": len(self.topology_data.get("inter_region_connectivity", {}).get("links", [])),
                "network_slices": len(self.topology_data.get("network_slices", {})),
                "query_timestamp": datetime.now().isoformat()
            }

        return overview

    def _summarize_core_network(self, core_network: Dict[str, Any]) -> Dict[str, Any]:
        """Summarize core network components."""
        summary = {
            "amf_instances": len(core_network.get("amf_instances", [])),
            "smf_instances": len(core_network.get("smf_instances", [])),
            "upf_instances": len(core_network.get("upf_instances", [])),
            "total_active_users": sum(
                amf.get("active_users", 0) for amf in core_network.get("amf_instances", [])
            ),
            "health_status": {}
        }

        # Calculate health status
        all_instances = (
            core_network.get("amf_instances", []) +
            core_network.get("smf_instances", []) +
            core_network.get("upf_instances", [])
        )

        healthy_count = sum(1 for instance in all_instances if instance.get("status") == "active")
        total_count = len(all_instances)

        if total_count > 0:
            summary["health_status"] = {
                "healthy_instances": healthy_count,
                "total_instances": total_count,
                "health_percentage": round((healthy_count / total_count) * 100, 1)
            }

        return summary

    def _summarize_access_network(self, access_network: Dict[str, Any]) -> Dict[str, Any]:
        """Summarize access network components."""
        gnb_sites = access_network.get("gnb_sites", [])

        total_cells = sum(len(site.get("cells", [])) for site in gnb_sites)
        total_users = sum(
            sum(cell.get("current_users", 0) for cell in site.get("cells", []))
            for site in gnb_sites
        )
        total_capacity = sum(
            sum(cell.get("max_users", 0) for cell in site.get("cells", []))
            for site in gnb_sites
        )

        healthy_sites = sum(1 for site in gnb_sites if site.get("status") == "active")

        summary = {
            "total_gnb_sites": len(gnb_sites),
            "healthy_sites": healthy_sites,
            "total_cells": total_cells,
            "total_connected_users": total_users,
            "total_capacity": total_capacity,
            "utilization_percentage": round((total_users / max(total_capacity, 1)) * 100, 1),
            "site_health_percentage": round((healthy_sites / max(len(gnb_sites), 1)) * 100, 1)
        }

        return summary

    def _summarize_transport_network(self, transport_network: Dict[str, Any]) -> Dict[str, Any]:
        """Summarize transport network components."""
        fiber_links = transport_network.get("fiber_links", [])
        microwave_links = transport_network.get("microwave_links", [])

        total_links = len(fiber_links) + len(microwave_links)
        active_links = sum(1 for link in fiber_links + microwave_links if link.get("status") == "active")

        summary = {
            "fiber_links": len(fiber_links),
            "microwave_links": len(microwave_links),
            "total_links": total_links,
            "active_links": active_links,
            "link_health_percentage": round((active_links / max(total_links, 1)) * 100, 1)
        }

        return summary

    def _aggregate_network_stats(self, regions: Dict[str, Any]) -> Dict[str, Any]:
        """Aggregate statistics across all regions."""
        stats = {
            "total_amf_instances": 0,
            "total_smf_instances": 0,
            "total_upf_instances": 0,
            "total_gnb_sites": 0,
            "total_cells": 0,
            "total_users": 0,
            "total_fiber_links": 0,
            "total_microwave_links": 0
        }

        for region_data in regions.values():
            core = region_data.get("core_network", {})
            access = region_data.get("access_network", {})
            transport = region_data.get("transport_network", {})

            stats["total_amf_instances"] += len(core.get("amf_instances", []))
            stats["total_smf_instances"] += len(core.get("smf_instances", []))
            stats["total_upf_instances"] += len(core.get("upf_instances", []))

            gnb_sites = access.get("gnb_sites", [])
            stats["total_gnb_sites"] += len(gnb_sites)

            for site in gnb_sites:
                cells = site.get("cells", [])
                stats["total_cells"] += len(cells)
                stats["total_users"] += sum(cell.get("current_users", 0) for cell in cells)

            stats["total_fiber_links"] += len(transport.get("fiber_links", []))
            stats["total_microwave_links"] += len(transport.get("microwave_links", []))

        return stats

    def get_component_details(self, component_id: str, region: Optional[str] = None) -> Dict[str, Any]:
        """Get detailed information about a specific network component."""
        logger.info(f"Getting details for component {component_id} in region {region}")

        if region and region not in self.topology_data.get("regions", {}):
            return {"error": f"Region {region} not found"}

        # Search for component across regions
        regions_to_search = [region] if region else list(self.topology_data.get("regions", {}).keys())

        for region_name in regions_to_search:
            region_data = self.topology_data["regions"][region_name]

            # Search in core network
            for nf_type in ["amf_instances", "smf_instances", "upf_instances"]:
                for nf in region_data.get("core_network", {}).get(nf_type, []):
                    if nf.get("id") == component_id:
                        return {
                            "component_id": component_id,
                            "component_type": nf_type.replace("_instances", "").upper(),
                            "region": region_name,
                            "details": nf,
                            "dependencies": self._get_component_dependencies(component_id, region_data),
                            "query_timestamp": datetime.now().isoformat()
                        }

            # Search in access network
            for site in region_data.get("access_network", {}).get("gnb_sites", []):
                if site.get("id") == component_id:
                    return {
                        "component_id": component_id,
                        "component_type": "gNB",
                        "region": region_name,
                        "details": site,
                        "dependencies": self._get_component_dependencies(component_id, region_data),
                        "query_timestamp": datetime.now().isoformat()
                    }

                # Search in cells
                for cell in site.get("cells", []):
                    if cell.get("cell_id") == component_id:
                        return {
                            "component_id": component_id,
                            "component_type": "Cell",
                            "region": region_name,
                            "parent_gnb": site.get("id"),
                            "details": cell,
                            "query_timestamp": datetime.now().isoformat()
                        }

        return {"error": f"Component {component_id} not found"}

    def _get_component_dependencies(self, component_id: str, region_data: Dict[str, Any]) -> Dict[str, List[str]]:
        """Get component dependencies and relationships."""
        dependencies = {
            "depends_on": [],
            "dependents": [],
            "related_components": []
        }

        # This is a simplified dependency analysis
        # In a real system, would have more complex dependency modeling

        if "AMF" in component_id:
            dependencies["depends_on"] = ["NRF", "AUSF", "UDM"]
            dependencies["dependents"] = [site["id"] for site in region_data.get("access_network", {}).get("gnb_sites", [])]

        elif "SMF" in component_id:
            dependencies["depends_on"] = ["AMF", "PCF", "UDM"]
            dependencies["dependents"] = [upf["id"] for upf in region_data.get("core_network", {}).get("upf_instances", [])]

        elif "UPF" in component_id:
            dependencies["depends_on"] = ["SMF"]
            dependencies["related_components"] = ["Transport_Network"]

        elif "gNB" in component_id:
            dependencies["depends_on"] = ["AMF", "Transport_Network"]
            # Find cells under this gNB
            for site in region_data.get("access_network", {}).get("gnb_sites", []):
                if site.get("id") == component_id:
                    dependencies["dependents"] = [cell["cell_id"] for cell in site.get("cells", [])]

        return dependencies

    def analyze_failure_impact(self, component_id: str, region: Optional[str] = None) -> Dict[str, Any]:
        """Analyze the impact of a component failure."""
        logger.info(f"Analyzing failure impact for {component_id}")

        # Get component details
        component_details = self.get_component_details(component_id, region)

        if "error" in component_details:
            return component_details

        component_type = component_details.get("component_type", "unknown").lower()
        region_name = component_details.get("region")

        # Check for predefined failure scenarios
        failure_scenarios = self.topology_data.get("failure_scenarios", {})
        predefined_scenario = self._find_matching_scenario(component_id, failure_scenarios)

        if predefined_scenario:
            impact_analysis = predefined_scenario.copy()
            impact_analysis["component_id"] = component_id
            impact_analysis["analysis_type"] = "predefined_scenario"
        else:
            # Generate impact analysis based on component type
            impact_analysis = self._generate_impact_analysis(component_details)

        impact_analysis["analysis_timestamp"] = datetime.now().isoformat()
        return impact_analysis

    def _find_matching_scenario(self, component_id: str, scenarios: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Find a matching predefined failure scenario."""
        for scenario_name, scenario_data in scenarios.items():
            scenario_desc = scenario_data.get("scenario", "")
            if component_id in scenario_desc:
                return scenario_data

        return None

    def _generate_impact_analysis(self, component_details: Dict[str, Any]) -> Dict[str, Any]:
        """Generate impact analysis for a component failure."""
        component_type = component_details.get("component_type", "").lower()
        component_data = component_details.get("details", {})

        if "amf" in component_type:
            served_gnbs = component_data.get("served_gnbs", 0)
            active_users = component_data.get("active_users", 0)

            return {
                "impact": {
                    "affected_users": active_users,
                    "affected_gnbs": served_gnbs,
                    "service_degradation": "registration_failures",
                    "estimated_recovery_minutes": 15
                },
                "mitigation": [
                    "Activate backup AMF instance",
                    "Redistribute load to other AMFs",
                    "Check database connectivity"
                ],
                "analysis_type": "generated"
            }

        elif "smf" in component_type:
            active_sessions = component_data.get("active_sessions", 0)

            return {
                "impact": {
                    "affected_sessions": active_sessions,
                    "service_degradation": "session_establishment_failure",
                    "estimated_recovery_minutes": 10
                },
                "mitigation": [
                    "Failover to backup SMF",
                    "Check UPF connectivity",
                    "Review session database"
                ],
                "analysis_type": "generated"
            }

        elif "gnb" in component_type:
            total_users = sum(cell.get("current_users", 0) for cell in component_data.get("cells", []))

            return {
                "impact": {
                    "affected_users": total_users,
                    "service_degradation": "complete_outage",
                    "coverage_loss": "local_area",
                    "estimated_recovery_minutes": 30
                },
                "mitigation": [
                    "Activate neighbor load balancing",
                    "Deploy mobile emergency cell",
                    "Check backhaul connectivity"
                ],
                "analysis_type": "generated"
            }

        else:
            return {
                "impact": {
                    "service_degradation": "unknown",
                    "estimated_recovery_minutes": 60
                },
                "mitigation": [
                    "Investigate component type and dependencies",
                    "Check standard recovery procedures"
                ],
                "analysis_type": "generic"
            }

    def get_network_path(self, source: str, destination: str, region: Optional[str] = None) -> Dict[str, Any]:
        """Analyze network path between two components."""
        logger.info(f"Analyzing network path from {source} to {destination}")

        # This is a simplified path analysis
        # In a real system, would use graph algorithms for shortest path
        path_analysis = {
            "source": source,
            "destination": destination,
            "region": region,
            "path_found": True,
            "hops": [
                {"component": source, "type": "origin"},
                {"component": "transport_link", "type": "transport"},
                {"component": destination, "type": "destination"}
            ],
            "path_quality": {
                "latency_ms": 2.5,
                "bandwidth_gbps": 10.0,
                "redundancy": "dual_path_available",
                "health_status": "optimal"
            },
            "potential_bottlenecks": [],
            "alternative_paths": [
                {
                    "path_id": "backup_path_1",
                    "hops": 4,
                    "latency_ms": 4.2,
                    "status": "available"
                }
            ],
            "analysis_timestamp": datetime.now().isoformat()
        }

        return path_analysis

    def get_service_area_info(self, area_id: str) -> Dict[str, Any]:
        """Get information about a specific service area."""
        logger.info(f"Getting service area info for {area_id}")

        service_areas = self.topology_data.get("service_areas", {})

        if area_id not in service_areas:
            return {
                "error": f"Service area {area_id} not found",
                "available_areas": list(service_areas.keys())
            }

        area_data = service_areas[area_id].copy()
        area_data["query_timestamp"] = datetime.now().isoformat()

        return area_data


# Initialize topology handler
topology_handler = NetworkTopology()

# Create FastMCP server
mcp = FastMCP("Network Topology Server")


@mcp.tool()
def get_network_topology(region: Optional[str] = None) -> Dict[str, Any]:
    """
    Get network topology overview for a region or entire network.

    Args:
        region: Specific region to query (e.g., US_WEST, US_EAST), or None for network-wide view

    Returns:
        Dictionary containing network topology information and statistics
    """
    return topology_handler.get_network_overview(region)


@mcp.tool()
def get_component_info(component_id: str, region: Optional[str] = None) -> Dict[str, Any]:
    """
    Get detailed information about a specific network component.

    Args:
        component_id: ID of the network component (e.g., AMF_US_WEST_001, gNB_SF_001)
        region: Optional region filter to narrow search

    Returns:
        Dictionary containing detailed component information and dependencies
    """
    return topology_handler.get_component_details(component_id, region)


@mcp.tool()
def analyze_failure_impact(component_id: str, region: Optional[str] = None) -> Dict[str, Any]:
    """
    Analyze the impact of a component failure on the network.

    Args:
        component_id: ID of the failing component
        region: Optional region filter

    Returns:
        Dictionary containing failure impact analysis and mitigation recommendations
    """
    return topology_handler.analyze_failure_impact(component_id, region)


@mcp.tool()
def find_network_path(source: str, destination: str, region: Optional[str] = None) -> Dict[str, Any]:
    """
    Find and analyze network path between two components.

    Args:
        source: Source component ID
        destination: Destination component ID
        region: Optional region filter

    Returns:
        Dictionary containing path analysis, quality metrics, and alternatives
    """
    return topology_handler.get_network_path(source, destination, region)


@mcp.tool()
def get_service_area_status(area_id: str) -> Dict[str, Any]:
    """
    Get status and information for a specific service area.

    Args:
        area_id: Service area identifier (e.g., SF_CENTRAL, NYC_MANHATTAN)

    Returns:
        Dictionary containing service area details and current status
    """
    return topology_handler.get_service_area_info(area_id)


@mcp.tool()
def get_network_dependencies(component_id: str, depth: int = 2) -> Dict[str, Any]:
    """
    Get dependency tree for a network component.

    Args:
        component_id: Component to analyze dependencies for
        depth: Depth of dependency analysis (1-3)

    Returns:
        Dictionary containing dependency tree and impact relationships
    """
    logger.info(f"Analyzing dependencies for {component_id} with depth {depth}")

    component_details = topology_handler.get_component_details(component_id)

    if "error" in component_details:
        return component_details

    dependencies = component_details.get("dependencies", {})

    # Expand dependency tree based on depth
    dependency_tree = {
        "root_component": component_id,
        "analysis_depth": depth,
        "direct_dependencies": dependencies,
        "dependency_impact": {
            "critical_dependencies": len(dependencies.get("depends_on", [])),
            "dependent_components": len(dependencies.get("dependents", [])),
            "failure_cascade_risk": "high" if len(dependencies.get("dependents", [])) > 5 else "medium"
        },
        "recommendations": [
            "Monitor critical dependencies closely",
            "Ensure backup systems are operational",
            "Implement redundancy for high-risk components"
        ],
        "analysis_timestamp": datetime.now().isoformat()
    }

    return dependency_tree


@mcp.tool()
def get_network_slice_info(slice_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Get information about network slices.

    Args:
        slice_id: Specific network slice ID, or None for all slices

    Returns:
        Dictionary containing network slice information and performance
    """
    logger.info(f"Getting network slice info for {slice_id or 'all slices'}")

    network_slices = topology_handler.topology_data.get("network_slices", {})

    if slice_id:
        if slice_id not in network_slices:
            return {
                "error": f"Network slice {slice_id} not found",
                "available_slices": list(network_slices.keys())
            }

        slice_data = network_slices[slice_id].copy()
        slice_data["query_timestamp"] = datetime.now().isoformat()
        return slice_data
    else:
        # Return all slices summary
        slice_summary = {
            "total_slices": len(network_slices),
            "slices": {}
        }

        for sid, sdata in network_slices.items():
            slice_summary["slices"][sid] = {
                "name": sdata.get("name"),
                "type": sdata.get("type"),
                "sla_compliance": self._check_sla_compliance(sdata),
                "resource_allocation": sdata.get("allocated_resources", {})
            }

        slice_summary["query_timestamp"] = datetime.now().isoformat()
        return slice_summary

    def _check_sla_compliance(self, slice_data: Dict[str, Any]) -> str:
        """Check if slice is meeting SLA requirements."""
        sla_req = slice_data.get("sla_requirements", {})
        current_perf = slice_data.get("current_performance", {})

        # Simple compliance check
        if (current_perf.get("avg_latency_ms", 0) <= sla_req.get("max_latency_ms", 0) and
            current_perf.get("availability_percent", 0) >= sla_req.get("availability_percent", 0)):
            return "compliant"
        else:
            return "non_compliant"


async def main():
    """Main function to run the MCP server."""
    logger.info("Starting Network Topology MCP Server...")

    try:
        # Reload topology data
        topology_handler._load_topology_data()

        # Run the server
        await mcp.run(transport="stdio")

    except Exception as e:
        logger.error(f"Server error: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())