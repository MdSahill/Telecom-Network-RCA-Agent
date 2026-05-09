#!/bin/bash

# deploy.sh - Deployment script for Telecom RCA Agent System
# Builds and deploys the complete system to k3s cluster

set -euo pipefail

# Configuration
NAMESPACE="telecom-rca"
REGISTRY="localhost:5000"
IMAGE_TAG="${IMAGE_TAG:-latest}"
DEPLOYMENT_MODE="${DEPLOYMENT_MODE:-development}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Show usage
show_usage() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  -h, --help              Show this help message"
    echo "  -m, --mode MODE         Deployment mode (development|production) [default: development]"
    echo "  -t, --tag TAG           Docker image tag [default: latest]"
    echo "  -n, --namespace NS      Kubernetes namespace [default: telecom-rca]"
    echo "  -r, --registry REG      Container registry [default: localhost:5000]"
    echo "  --skip-build           Skip Docker image building"
    echo "  --skip-push            Skip pushing images to registry"
    echo "  --clean                Clean existing deployment first"
    echo ""
    echo "Examples:"
    echo "  $0                      # Deploy in development mode"
    echo "  $0 -m production        # Deploy in production mode"
    echo "  $0 --clean              # Clean and redeploy"
    echo "  $0 --skip-build         # Deploy without building new images"
}

# Parse command line arguments
parse_args() {
    SKIP_BUILD=false
    SKIP_PUSH=false
    CLEAN_DEPLOY=false

    while [[ $# -gt 0 ]]; do
        case $1 in
            -h|--help)
                show_usage
                exit 0
                ;;
            -m|--mode)
                DEPLOYMENT_MODE="$2"
                shift 2
                ;;
            -t|--tag)
                IMAGE_TAG="$2"
                shift 2
                ;;
            -n|--namespace)
                NAMESPACE="$2"
                shift 2
                ;;
            -r|--registry)
                REGISTRY="$2"
                shift 2
                ;;
            --skip-build)
                SKIP_BUILD=true
                shift
                ;;
            --skip-push)
                SKIP_PUSH=true
                shift
                ;;
            --clean)
                CLEAN_DEPLOY=true
                shift
                ;;
            *)
                log_error "Unknown option: $1"
                show_usage
                exit 1
                ;;
        esac
    done
}

# Validate environment
validate_environment() {
    log_info "Validating environment..."

    # Check if kubectl is available and configured
    if ! command -v kubectl >/dev/null 2>&1; then
        log_error "kubectl is not installed or not in PATH"
        exit 1
    fi

    # Check cluster connectivity
    if ! kubectl cluster-info >/dev/null 2>&1; then
        log_error "Cannot connect to Kubernetes cluster"
        exit 1
    fi

    # Check if namespace exists
    if ! kubectl get namespace $NAMESPACE >/dev/null 2>&1; then
        log_warning "Namespace $NAMESPACE does not exist. Creating..."
        kubectl create namespace $NAMESPACE
    fi

    # Check if Docker is available
    if ! command -v docker >/dev/null 2>&1; then
        log_error "Docker is not installed or not in PATH"
        exit 1
    fi

    # Check if registry is accessible
    if ! curl -f http://$REGISTRY/v2/ >/dev/null 2>&1; then
        log_error "Cannot access container registry at $REGISTRY"
        exit 1
    fi

    # Validate deployment mode
    if [[ "$DEPLOYMENT_MODE" != "development" && "$DEPLOYMENT_MODE" != "production" ]]; then
        log_error "Invalid deployment mode: $DEPLOYMENT_MODE. Must be 'development' or 'production'"
        exit 1
    fi

    log_success "Environment validation completed"
}

# Build Docker images
build_images() {
    if [[ "$SKIP_BUILD" == "true" ]]; then
        log_warning "Skipping Docker image building"
        return 0
    fi

    log_info "Building Docker images..."

    # Build main application image
    docker build -t telecom-rca-agent:$IMAGE_TAG --target $DEPLOYMENT_MODE .

    # Build MCP servers image
    docker build -t telecom-rca-mcp-servers:$IMAGE_TAG --target mcp-servers .

    # Build worker image
    docker build -t telecom-rca-worker:$IMAGE_TAG --target worker .

    log_success "Docker images built successfully"
}

# Tag and push images to registry
push_images() {
    if [[ "$SKIP_PUSH" == "true" ]]; then
        log_warning "Skipping pushing images to registry"
        return 0
    fi

    log_info "Pushing images to registry: $REGISTRY"

    # Tag and push images
    local images=(
        "telecom-rca-agent:$IMAGE_TAG"
        "telecom-rca-mcp-servers:$IMAGE_TAG"
        "telecom-rca-worker:$IMAGE_TAG"
    )

    for image in "${images[@]}"; do
        local image_name=$(echo $image | cut -d: -f1)
        docker tag $image $REGISTRY/$image
        docker push $REGISTRY/$image
        log_success "Pushed $REGISTRY/$image"
    done
}

# Clean existing deployment
clean_deployment() {
    if [[ "$CLEAN_DEPLOY" == "false" ]]; then
        return 0
    fi

    log_info "Cleaning existing deployment..."

    # Delete existing resources
    kubectl delete -f k8s-manifests/ --ignore-not-found=true -n $NAMESPACE

    # Wait for pods to terminate
    kubectl wait --for=delete pod -l app.kubernetes.io/part-of=telecom-rca -n $NAMESPACE --timeout=60s || true

    log_success "Existing deployment cleaned"
}

# Deploy ConfigMaps
deploy_configmaps() {
    log_info "Deploying ConfigMaps..."

    # Create ConfigMap for application configuration
    kubectl create configmap telecom-rca-config \
        --from-env-file=.env.example \
        --namespace=$NAMESPACE \
        --dry-run=client -o yaml | kubectl apply -f -

    # Create ConfigMap for synthetic data
    kubectl create configmap synthetic-data \
        --from-file=data/synthetic/ \
        --namespace=$NAMESPACE \
        --dry-run=client -o yaml | kubectl apply -f -

    log_success "ConfigMaps deployed"
}

# Deploy secrets
deploy_secrets() {
    log_info "Deploying secrets..."

    # Create secret for API keys (if .env file exists)
    if [[ -f .env ]]; then
        kubectl create secret generic telecom-rca-secrets \
            --from-env-file=.env \
            --namespace=$NAMESPACE \
            --dry-run=client -o yaml | kubectl apply -f -
    else
        log_warning ".env file not found. Using default secrets from .env.example"
        kubectl create secret generic telecom-rca-secrets \
            --from-env-file=.env.example \
            --namespace=$NAMESPACE \
            --dry-run=client -o yaml | kubectl apply -f -
    fi

    log_success "Secrets deployed"
}

# Update Kubernetes manifests with current configuration
update_manifests() {
    log_info "Updating Kubernetes manifests..."

    # Create temporary directory for processed manifests
    local temp_dir=$(mktemp -d)

    # Process each manifest file
    find k8s-manifests -name "*.yaml" -type f | while read -r manifest; do
        local output_file="$temp_dir/$(basename $manifest)"

        # Substitute variables in manifest files
        sed -e "s|{{REGISTRY}}|$REGISTRY|g" \
            -e "s|{{IMAGE_TAG}}|$IMAGE_TAG|g" \
            -e "s|{{NAMESPACE}}|$NAMESPACE|g" \
            -e "s|{{DEPLOYMENT_MODE}}|$DEPLOYMENT_MODE|g" \
            "$manifest" > "$output_file"
    done

    # Store processed manifests path
    export PROCESSED_MANIFESTS_DIR="$temp_dir"

    log_success "Kubernetes manifests updated"
}

# Deploy applications
deploy_applications() {
    log_info "Deploying applications to Kubernetes..."

    # Deploy in specific order to handle dependencies
    local deployment_order=(
        "deployments/milvus-deployment.yaml"
        "services/milvus-service.yaml"
        "deployments/redis-deployment.yaml"
        "services/redis-service.yaml"
        "deployments/mcp-servers-deployment.yaml"
        "services/mcp-servers-service.yaml"
        "deployments/orchestrator-deployment.yaml"
        "services/orchestrator-service.yaml"
        "deployments/worker-deployment.yaml"
        "deployments/dashboard-deployment.yaml"
        "services/dashboard-service.yaml"
        "ingress.yaml"
    )

    for manifest in "${deployment_order[@]}"; do
        local manifest_path="k8s-manifests/$manifest"
        if [[ -f "$manifest_path" ]]; then
            # Process and apply manifest
            sed -e "s|{{REGISTRY}}|$REGISTRY|g" \
                -e "s|{{IMAGE_TAG}}|$IMAGE_TAG|g" \
                -e "s|{{NAMESPACE}}|$NAMESPACE|g" \
                -e "s|{{DEPLOYMENT_MODE}}|$DEPLOYMENT_MODE|g" \
                "$manifest_path" | kubectl apply -f - -n $NAMESPACE
        else
            log_warning "Manifest not found: $manifest_path"
        fi
    done

    log_success "Applications deployed to Kubernetes"
}

# Wait for deployments to be ready
wait_for_deployments() {
    log_info "Waiting for deployments to be ready..."

    # Wait for main deployments
    local deployments=(
        "telecom-rca-orchestrator"
        "telecom-rca-dashboard"
        "telecom-rca-mcp-servers"
    )

    for deployment in "${deployments[@]}"; do
        log_info "Waiting for deployment: $deployment"
        kubectl rollout status deployment/$deployment -n $NAMESPACE --timeout=300s || {
            log_error "Deployment $deployment failed to become ready"
            return 1
        }
    done

    # Wait for all pods to be ready
    kubectl wait --for=condition=ready pod -l app.kubernetes.io/part-of=telecom-rca -n $NAMESPACE --timeout=300s

    log_success "All deployments are ready"
}

# Verify deployment
verify_deployment() {
    log_info "Verifying deployment..."

    # Check pod status
    local failed_pods=$(kubectl get pods -n $NAMESPACE --no-headers | grep -v Running | grep -v Completed | wc -l)
    if [[ $failed_pods -gt 0 ]]; then
        log_error "$failed_pods pod(s) are not in Running state"
        kubectl get pods -n $NAMESPACE
        return 1
    fi

    # Check service endpoints
    local services=$(kubectl get services -n $NAMESPACE -o jsonpath='{.items[*].metadata.name}')
    for service in $services; do
        local endpoints=$(kubectl get endpoints $service -n $NAMESPACE -o jsonpath='{.subsets[*].addresses[*].ip}' | wc -w)
        if [[ $endpoints -eq 0 ]]; then
            log_warning "Service $service has no endpoints"
        fi
    done

    # Test health endpoints (if available)
    log_info "Testing application health..."
    kubectl port-forward -n $NAMESPACE svc/telecom-rca-orchestrator 8000:8000 &
    local port_forward_pid=$!
    sleep 5

    if curl -f http://localhost:8000/health >/dev/null 2>&1; then
        log_success "Application health check passed"
    else
        log_warning "Application health check failed or endpoint not available"
    fi

    kill $port_forward_pid 2>/dev/null || true

    log_success "Deployment verification completed"
}

# Show deployment information
show_deployment_info() {
    log_info "Deployment Information:"
    echo "======================"
    echo "Namespace: $NAMESPACE"
    echo "Mode: $DEPLOYMENT_MODE"
    echo "Image Tag: $IMAGE_TAG"
    echo "Registry: $REGISTRY"
    echo ""

    echo "Pods:"
    kubectl get pods -n $NAMESPACE

    echo ""
    echo "Services:"
    kubectl get services -n $NAMESPACE

    echo ""
    echo "Access Information:"
    echo "- Dashboard: kubectl port-forward -n $NAMESPACE svc/telecom-rca-dashboard 8501:8501"
    echo "- API: kubectl port-forward -n $NAMESPACE svc/telecom-rca-orchestrator 8000:8000"
    echo "- Prometheus MCP: kubectl port-forward -n $NAMESPACE svc/telecom-rca-mcp-servers 8001:8001"
    echo "- Ticketing MCP: kubectl port-forward -n $NAMESPACE svc/telecom-rca-mcp-servers 8002:8002"
    echo "- Topology MCP: kubectl port-forward -n $NAMESPACE svc/telecom-rca-mcp-servers 8003:8003"
    echo ""

    echo "Useful commands:"
    echo "- kubectl logs -f deployment/telecom-rca-orchestrator -n $NAMESPACE"
    echo "- kubectl get events -n $NAMESPACE --sort-by='.lastTimestamp'"
    echo "- kubectl describe pod <pod-name> -n $NAMESPACE"
}

# Cleanup function
cleanup() {
    # Clean up any temporary files or processes
    if [[ -n "${PROCESSED_MANIFESTS_DIR:-}" ]] && [[ -d "$PROCESSED_MANIFESTS_DIR" ]]; then
        rm -rf "$PROCESSED_MANIFESTS_DIR"
    fi
}

# Main function
main() {
    log_info "Starting deployment of Telecom RCA Agent System..."

    # Set trap for cleanup
    trap cleanup EXIT

    # Parse arguments
    parse_args "$@"

    # Run deployment steps
    validate_environment
    clean_deployment
    build_images
    push_images
    deploy_configmaps
    deploy_secrets
    deploy_applications
    wait_for_deployments
    verify_deployment
    show_deployment_info

    log_success "Deployment completed successfully!"
    log_info "Access the dashboard at: kubectl port-forward -n $NAMESPACE svc/telecom-rca-dashboard 8501:8501"
}

# Run main function if script is executed directly
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    main "$@"
fi