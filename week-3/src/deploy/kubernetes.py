"""Kubernetes manifest generator for cloud deployment."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ContainerPort:
    """A container port specification."""
    container_port: int
    name: str = ""
    protocol: str = "TCP"

    def to_dict(self) -> dict:
        d: dict = {"containerPort": self.container_port, "protocol": self.protocol}
        if self.name:
            d["name"] = self.name
        return d


@dataclass
class EnvVar:
    """A Kubernetes environment variable."""
    name: str
    value: str = ""
    secret_ref: str = ""
    secret_key: str = ""

    def to_dict(self) -> dict:
        d: dict = {"name": self.name}
        if self.secret_ref:
            d["valueFrom"] = {
                "secretKeyRef": {
                    "name": self.secret_ref,
                    "key": self.secret_key or self.name.lower(),
                },
            }
        else:
            d["value"] = self.value
        return d


@dataclass
class ResourceRequirements:
    """CPU/memory resource requests and limits."""
    cpu_request: str = "100m"
    cpu_limit: str = "500m"
    memory_request: str = "128Mi"
    memory_limit: str = "512Mi"

    def to_dict(self) -> dict:
        return {
            "requests": {"cpu": self.cpu_request, "memory": self.memory_request},
            "limits": {"cpu": self.cpu_limit, "memory": self.memory_limit},
        }


@dataclass
class HealthProbe:
    """Kubernetes health probe configuration."""
    path: str
    port: int
    initial_delay_seconds: int = 10
    period_seconds: int = 10
    timeout_seconds: int = 5
    failure_threshold: int = 3

    def to_dict(self) -> dict:
        return {
            "httpGet": {"path": self.path, "port": self.port},
            "initialDelaySeconds": self.initial_delay_seconds,
            "periodSeconds": self.period_seconds,
            "timeoutSeconds": self.timeout_seconds,
            "failureThreshold": self.failure_threshold,
        }


@dataclass
class Container:
    """A Kubernetes container spec."""
    name: str
    image: str
    ports: list[ContainerPort] = field(default_factory=list)
    env: list[EnvVar] = field(default_factory=list)
    resources: ResourceRequirements = field(default_factory=ResourceRequirements)
    liveness_probe: HealthProbe | None = None
    readiness_probe: HealthProbe | None = None

    def to_dict(self) -> dict:
        d: dict = {
            "name": self.name,
            "image": self.image,
            "resources": self.resources.to_dict(),
        }
        if self.ports:
            d["ports"] = [p.to_dict() for p in self.ports]
        if self.env:
            d["env"] = [e.to_dict() for e in self.env]
        if self.liveness_probe:
            d["livenessProbe"] = self.liveness_probe.to_dict()
        if self.readiness_probe:
            d["readinessProbe"] = self.readiness_probe.to_dict()
        return d


@dataclass
class K8sDeployment:
    """A Kubernetes Deployment manifest."""
    name: str
    namespace: str = "default"
    replicas: int = 2
    containers: list[Container] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        labels = self.labels or {"app": self.name}
        return {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": {"name": self.name, "namespace": self.namespace, "labels": labels},
            "spec": {
                "replicas": self.replicas,
                "selector": {"matchLabels": labels},
                "template": {
                    "metadata": {"labels": labels},
                    "spec": {
                        "containers": [c.to_dict() for c in self.containers],
                    },
                },
            },
        }


@dataclass
class K8sService:
    """A Kubernetes Service manifest."""
    name: str
    namespace: str = "default"
    port: int = 80
    target_port: int = 8000
    service_type: str = "ClusterIP"
    labels: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        labels = self.labels or {"app": self.name}
        return {
            "apiVersion": "v1",
            "kind": "Service",
            "metadata": {"name": self.name, "namespace": self.namespace},
            "spec": {
                "type": self.service_type,
                "selector": labels,
                "ports": [{"port": self.port, "targetPort": self.target_port, "protocol": "TCP"}],
            },
        }


@dataclass
class K8sIngress:
    """A Kubernetes Ingress manifest."""
    name: str
    namespace: str = "default"
    host: str = ""
    service_name: str = ""
    service_port: int = 80
    tls: bool = False
    annotations: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        d: dict = {
            "apiVersion": "networking.k8s.io/v1",
            "kind": "Ingress",
            "metadata": {
                "name": self.name,
                "namespace": self.namespace,
            },
            "spec": {
                "rules": [{
                    "host": self.host,
                    "http": {
                        "paths": [{
                            "path": "/",
                            "pathType": "Prefix",
                            "backend": {
                                "service": {
                                    "name": self.service_name or self.name,
                                    "port": {"number": self.service_port},
                                },
                            },
                        }],
                    },
                }],
            },
        }
        if self.annotations:
            d["metadata"]["annotations"] = self.annotations
        if self.tls and self.host:
            d["spec"]["tls"] = [{"hosts": [self.host], "secretName": f"{self.name}-tls"}]
        return d


@dataclass
class K8sHPA:
    """Horizontal Pod Autoscaler."""
    name: str
    namespace: str = "default"
    target_deployment: str = ""
    min_replicas: int = 2
    max_replicas: int = 10
    target_cpu_utilization: int = 70

    def to_dict(self) -> dict:
        return {
            "apiVersion": "autoscaling/v2",
            "kind": "HorizontalPodAutoscaler",
            "metadata": {"name": self.name, "namespace": self.namespace},
            "spec": {
                "scaleTargetRef": {
                    "apiVersion": "apps/v1",
                    "kind": "Deployment",
                    "name": self.target_deployment or self.name,
                },
                "minReplicas": self.min_replicas,
                "maxReplicas": self.max_replicas,
                "metrics": [{
                    "type": "Resource",
                    "resource": {
                        "name": "cpu",
                        "target": {
                            "type": "Utilization",
                            "averageUtilization": self.target_cpu_utilization,
                        },
                    },
                }],
            },
        }


# ── Preset generators ─────────────────────────────────────────

def generate_app_deployment(
    app_name: str = "shipai",
    image: str = "ghcr.io/shipai:latest",
    replicas: int = 2,
    port: int = 8000,
    namespace: str = "default",
) -> K8sDeployment:
    """Generate a Kubernetes Deployment for the app."""
    container = Container(
        name=app_name,
        image=image,
        ports=[ContainerPort(container_port=port, name="http")],
        env=[
            EnvVar(name="APP_ENV", value="production"),
            EnvVar(name="API_PORT", value=str(port)),
            EnvVar(name="API_WORKERS", value="4"),
        ],
        resources=ResourceRequirements(
            cpu_request="250m", cpu_limit="1000m",
            memory_request="256Mi", memory_limit="1Gi",
        ),
        liveness_probe=HealthProbe(path="/healthz", port=port, initial_delay_seconds=15),
        readiness_probe=HealthProbe(path="/readyz", port=port, initial_delay_seconds=5),
    )
    return K8sDeployment(
        name=app_name,
        namespace=namespace,
        replicas=replicas,
        containers=[container],
        labels={"app": app_name, "tier": "backend"},
    )


def generate_app_service(
    app_name: str = "shipai",
    port: int = 80,
    target_port: int = 8000,
    namespace: str = "default",
    service_type: str = "ClusterIP",
) -> K8sService:
    """Generate a Kubernetes Service for the app."""
    return K8sService(
        name=app_name,
        namespace=namespace,
        port=port,
        target_port=target_port,
        service_type=service_type,
        labels={"app": app_name, "tier": "backend"},
    )


def generate_app_hpa(
    app_name: str = "shipai",
    min_replicas: int = 2,
    max_replicas: int = 10,
    namespace: str = "default",
) -> K8sHPA:
    """Generate a Horizontal Pod Autoscaler."""
    return K8sHPA(
        name=f"{app_name}-hpa",
        namespace=namespace,
        target_deployment=app_name,
        min_replicas=min_replicas,
        max_replicas=max_replicas,
    )


def render_yaml_manifest(obj: dict, indent: int = 0) -> str:
    """Render a Kubernetes object dict as YAML (simplified serializer)."""
    lines: list[str] = []
    prefix = "  " * indent
    for key, value in obj.items():
        if isinstance(value, dict):
            lines.append(f"{prefix}{key}:")
            lines.append(render_yaml_manifest(value, indent + 1))
        elif isinstance(value, list):
            lines.append(f"{prefix}{key}:")
            for item in value:
                if isinstance(item, dict):
                    # First key of dict gets the dash
                    first = True
                    for k, v in item.items():
                        if first:
                            if isinstance(v, dict):
                                lines.append(f"{prefix}  - {k}:")
                                lines.append(render_yaml_manifest(v, indent + 2))
                            else:
                                lines.append(f"{prefix}  - {k}: {v}")
                            first = False
                        else:
                            if isinstance(v, dict):
                                lines.append(f"{prefix}    {k}:")
                                lines.append(render_yaml_manifest(v, indent + 3))
                            else:
                                lines.append(f"{prefix}    {k}: {v}")
                else:
                    lines.append(f"{prefix}  - {item}")
        elif isinstance(value, bool):
            lines.append(f"{prefix}{key}: {'true' if value else 'false'}")
        else:
            lines.append(f"{prefix}{key}: {value}")
    return "\n".join(lines)
