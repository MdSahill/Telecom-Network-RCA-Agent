#!/bin/bash

# setup_k3s.sh - K3s setup script for Telecom RCA Agent System
# This script installs and configures k3s for local development and testing

set -euo pipefail

# Configuration
K3S_VERSION="v1.28.5+k3s1"
CLUSTER_NAME="telecom-rca-cluster"
NAMESPACE="telecom-rca"
REGISTRY_PORT="5000"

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

# Check if running as root
check_root() {
    if [[ $EUID -eq 0 ]]; then
        log_error "This script should not be run as root"
        exit 1
    fi
}

# Check system requirements
check_requirements() {
    log_info "Checking system requirements..."

    # Check OS
    if [[ "$OSTYPE" != "linux-gnu"* ]] && [[ "$OSTYPE" != "darwin"* ]]; then
        log_error "Unsupported operating system: $OSTYPE"
        exit 1
    fi

    # Check available memory (minimum 4GB recommended)
    if [[ "$OSTYPE" == "linux-gnu"* ]]; then
        MEM_KB=$(grep MemTotal /proc/meminfo | awk '{print $2}')
        MEM_GB=$((MEM_KB / 1024 / 1024))
    elif [[ "$OSTYPE" == "darwin"* ]]; then
        MEM_BYTES=$(sysctl -n hw.memsize)
        MEM_GB=$((MEM_BYTES / 1024 / 1024 / 1024))
    fi

    if [[ $MEM_GB -lt 4 ]]; then
        log_warning "Only ${MEM_GB}GB RAM detected. 4GB+ recommended for optimal performance."
    fi

    # Check disk space (minimum 20GB recommended)
    DISK_AVAIL=$(df -BG . | awk 'NR==2 {print $4}' | sed 's/G//')
    if [[ $DISK_AVAIL -lt 20 ]]; then
        log_warning "Only ${DISK_AVAIL}GB disk space available. 20GB+ recommended."
    fi

    log_success "System requirements check completed"
}

# Install k3s
install_k3s() {
    log_info "Installing k3s..."

    # Check if k3s is already installed
    if command -v k3s >/dev/null 2>&1; then
        log_warning "k3s is already installed. Skipping installation."
        return 0
    fi

    # Install k3s
    curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=$K3S_VERSION sh -s - \
        --write-kubeconfig-mode 644 \
        --cluster-init \
        --disable traefik \
        --disable servicelb

    # Wait for k3s to be ready
    log_info "Waiting for k3s to be ready..."
    sleep 10

    # Check if k3s is running
    if sudo systemctl is-active --quiet k3s; then
        log_success "k3s installed and running successfully"
    else
        log_error "k3s installation failed"
        exit 1
    fi
}

# Configure kubectl
configure_kubectl() {
    log_info "Configuring kubectl..."

    # Create .kube directory
    mkdir -p ~/.kube

    # Copy kubeconfig
    sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
    sudo chown $USER:$USER ~/.kube/config
    chmod 600 ~/.kube/config

    # Update kubeconfig server address
    sed -i.bak 's/127.0.0.1/localhost/g' ~/.kube/config

    # Test kubectl
    if kubectl cluster-info >/dev/null 2>&1; then
        log_success "kubectl configured successfully"
    else
        log_error "kubectl configuration failed"
        exit 1
    fi
}

# Install Helm
install_helm() {
    log_info "Installing Helm..."

    # Check if Helm is already installed
    if command -v helm >/dev/null 2>&1; then
        log_warning "Helm is already installed. Skipping installation."
        return 0
    fi

    # Install Helm
    curl -fsSL -o get_helm.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3
    chmod 700 get_helm.sh
    ./get_helm.sh
    rm get_helm.sh

    if command -v helm >/dev/null 2>&1; then
        log_success "Helm installed successfully"
    else
        log_error "Helm installation failed"
        exit 1
    fi
}

# Setup local container registry
setup_registry() {
    log_info "Setting up local container registry..."

    # Check if registry is already running
    if docker ps | grep -q "registry:2"; then
        log_warning "Container registry is already running. Skipping setup."
        return 0
    fi

    # Start local registry
    docker run -d \
        --restart=always \
        --name registry \
        -p ${REGISTRY_PORT}:5000 \
        registry:2

    # Wait for registry to be ready
    sleep 5

    # Test registry
    if curl -f http://localhost:${REGISTRY_PORT}/v2/ >/dev/null 2>&1; then
        log_success "Local container registry is running on port ${REGISTRY_PORT}"
    else
        log_error "Container registry setup failed"
        exit 1
    fi
}

# Create namespace
create_namespace() {
    log_info "Creating namespace: $NAMESPACE"

    # Create namespace if it doesn't exist
    if ! kubectl get namespace $NAMESPACE >/dev/null 2>&1; then
        kubectl create namespace $NAMESPACE
        log_success "Namespace '$NAMESPACE' created"
    else
        log_warning "Namespace '$NAMESPACE' already exists"
    fi
}

# Install Milvus via Helm
install_milvus() {
    log_info "Installing Milvus via Helm..."

    # Add Milvus Helm repository
    helm repo add milvus https://zilliztech.github.io/milvus-helm/
    helm repo update

    # Check if Milvus is already installed
    if helm list -n $NAMESPACE | grep -q milvus; then
        log_warning "Milvus is already installed. Skipping installation."
        return 0
    fi

    # Install Milvus
    helm install milvus milvus/milvus \
        --namespace $NAMESPACE \
        --set cluster.enabled=false \
        --set etcd.replicaCount=1 \
        --set minio.mode=standalone \
        --set pulsar.enabled=false \
        --wait \
        --timeout=10m

    # Wait for Milvus to be ready
    log_info "Waiting for Milvus to be ready..."
    kubectl wait --for=condition=ready pod -l app.kubernetes.io/name=milvus -n $NAMESPACE --timeout=300s

    log_success "Milvus installed successfully"
}

# Install monitoring stack
install_monitoring() {
    log_info "Installing monitoring stack..."

    # Add Prometheus Helm repository
    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
    helm repo update

    # Install Prometheus
    if ! helm list -n $NAMESPACE | grep -q prometheus; then
        helm install prometheus prometheus-community/kube-prometheus-stack \
            --namespace $NAMESPACE \
            --set prometheus.prometheusSpec.storageSpec.volumeClaimTemplate.spec.resources.requests.storage=10Gi \
            --set grafana.persistence.enabled=true \
            --set grafana.persistence.size=1Gi \
            --wait \
            --timeout=10m

        log_success "Monitoring stack installed successfully"
    else
        log_warning "Monitoring stack is already installed"
    fi
}

# Configure ingress
configure_ingress() {
    log_info "Configuring ingress controller..."

    # Install NGINX ingress controller
    if ! kubectl get deployment -n ingress-nginx ingress-nginx-controller >/dev/null 2>&1; then
        kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.8.2/deploy/static/provider/cloud/deploy.yaml

        # Wait for ingress controller to be ready
        kubectl wait --namespace ingress-nginx \
            --for=condition=ready pod \
            --selector=app.kubernetes.io/component=controller \
            --timeout=90s

        log_success "Ingress controller configured successfully"
    else
        log_warning "Ingress controller is already configured"
    fi
}

# Verify installation
verify_installation() {
    log_info "Verifying installation..."

    # Check k3s status
    if ! sudo systemctl is-active --quiet k3s; then
        log_error "k3s is not running"
        return 1
    fi

    # Check kubectl connectivity
    if ! kubectl cluster-info >/dev/null 2>&1; then
        log_error "kubectl is not working properly"
        return 1
    fi

    # Check nodes
    local node_count=$(kubectl get nodes --no-headers | wc -l)
    if [[ $node_count -eq 0 ]]; then
        log_error "No nodes found in the cluster"
        return 1
    fi

    # Check namespace
    if ! kubectl get namespace $NAMESPACE >/dev/null 2>&1; then
        log_error "Namespace $NAMESPACE not found"
        return 1
    fi

    # Check Milvus
    local milvus_pods=$(kubectl get pods -n $NAMESPACE -l app.kubernetes.io/name=milvus --no-headers | wc -l)
    if [[ $milvus_pods -eq 0 ]]; then
        log_warning "Milvus pods not found"
    fi

    log_success "Installation verification completed"
}

# Print cluster info
print_cluster_info() {
    log_info "Cluster Information:"
    echo "===================="
    echo "Cluster Name: $CLUSTER_NAME"
    echo "Namespace: $NAMESPACE"
    echo "Registry: localhost:$REGISTRY_PORT"
    echo ""
    echo "Services:"
    echo "- Kubernetes Dashboard: kubectl proxy (then http://localhost:8001/api/v1/namespaces/kubernetes-dashboard/services/https:kubernetes-dashboard:/proxy/)"
    echo "- Grafana: kubectl port-forward -n $NAMESPACE svc/prometheus-grafana 3000:80"
    echo "- Prometheus: kubectl port-forward -n $NAMESPACE svc/prometheus-kube-prometheus-prometheus 9090:9090"
    echo "- Milvus: kubectl port-forward -n $NAMESPACE svc/milvus 19530:19530"
    echo ""
    echo "Useful commands:"
    echo "- kubectl get pods -n $NAMESPACE"
    echo "- kubectl logs -f deployment/telecom-rca-app -n $NAMESPACE"
    echo "- helm list -n $NAMESPACE"
}

# Cleanup function
cleanup() {
    log_info "Cleaning up temporary files..."
    rm -f get_helm.sh
}

# Main function
main() {
    log_info "Starting k3s setup for Telecom RCA Agent System..."

    # Set trap for cleanup
    trap cleanup EXIT

    # Run setup steps
    check_root
    check_requirements

    # Install components
    install_k3s
    configure_kubectl
    install_helm
    setup_registry
    create_namespace
    install_milvus
    install_monitoring
    configure_ingress

    # Verify and display info
    verify_installation
    print_cluster_info

    log_success "k3s setup completed successfully!"
    log_info "You can now deploy the Telecom RCA Agent system using: ./scripts/deploy.sh"
}

# Run main function if script is executed directly
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    main "$@"
fi