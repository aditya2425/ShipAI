"""Tests for Kubernetes manifest generator."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.deploy.kubernetes import (
    ContainerPort, EnvVar, ResourceRequirements, HealthProbe,
    Container, K8sDeployment, K8sService, K8sIngress, K8sHPA,
    generate_app_deployment, generate_app_service,
    generate_app_hpa, render_yaml_manifest,
)


class TestContainerPort:
    def test_basic(self):
        p = ContainerPort(container_port=8000)
        d = p.to_dict()
        assert d["containerPort"] == 8000
        assert d["protocol"] == "TCP"

    def test_with_name(self):
        p = ContainerPort(container_port=8000, name="http")
        d = p.to_dict()
        assert d["name"] == "http"

    def test_no_name_excluded(self):
        p = ContainerPort(container_port=8000)
        d = p.to_dict()
        assert "name" not in d


class TestEnvVar:
    def test_plain_value(self):
        e = EnvVar(name="APP_ENV", value="production")
        d = e.to_dict()
        assert d["name"] == "APP_ENV"
        assert d["value"] == "production"

    def test_secret_ref(self):
        e = EnvVar(name="DB_PASSWORD", secret_ref="db-secrets", secret_key="password")
        d = e.to_dict()
        assert "valueFrom" in d
        assert d["valueFrom"]["secretKeyRef"]["name"] == "db-secrets"
        assert d["valueFrom"]["secretKeyRef"]["key"] == "password"

    def test_secret_ref_default_key(self):
        e = EnvVar(name="DB_PASSWORD", secret_ref="db-secrets")
        d = e.to_dict()
        assert d["valueFrom"]["secretKeyRef"]["key"] == "db_password"


class TestResourceRequirements:
    def test_defaults(self):
        r = ResourceRequirements()
        d = r.to_dict()
        assert d["requests"]["cpu"] == "100m"
        assert d["limits"]["memory"] == "512Mi"

    def test_custom(self):
        r = ResourceRequirements(cpu_request="250m", memory_limit="1Gi")
        d = r.to_dict()
        assert d["requests"]["cpu"] == "250m"
        assert d["limits"]["memory"] == "1Gi"


class TestHealthProbe:
    def test_basic(self):
        h = HealthProbe(path="/healthz", port=8000)
        d = h.to_dict()
        assert d["httpGet"]["path"] == "/healthz"
        assert d["httpGet"]["port"] == 8000
        assert d["initialDelaySeconds"] == 10
        assert d["periodSeconds"] == 10

    def test_custom_timings(self):
        h = HealthProbe(path="/healthz", port=8000,
                        initial_delay_seconds=30, failure_threshold=5)
        d = h.to_dict()
        assert d["initialDelaySeconds"] == 30
        assert d["failureThreshold"] == 5


class TestContainer:
    def test_basic(self):
        c = Container(name="app", image="myapp:latest")
        d = c.to_dict()
        assert d["name"] == "app"
        assert d["image"] == "myapp:latest"
        assert "resources" in d

    def test_with_ports(self):
        c = Container(name="app", image="myapp:latest",
                      ports=[ContainerPort(container_port=8000)])
        d = c.to_dict()
        assert len(d["ports"]) == 1

    def test_with_env(self):
        c = Container(name="app", image="myapp:latest",
                      env=[EnvVar(name="APP_ENV", value="prod")])
        d = c.to_dict()
        assert len(d["env"]) == 1

    def test_with_probes(self):
        c = Container(
            name="app", image="myapp:latest",
            liveness_probe=HealthProbe(path="/healthz", port=8000),
            readiness_probe=HealthProbe(path="/readyz", port=8000),
        )
        d = c.to_dict()
        assert "livenessProbe" in d
        assert "readinessProbe" in d

    def test_no_probes_excluded(self):
        c = Container(name="app", image="myapp:latest")
        d = c.to_dict()
        assert "livenessProbe" not in d
        assert "readinessProbe" not in d

    def test_no_ports_excluded(self):
        c = Container(name="app", image="myapp:latest")
        d = c.to_dict()
        assert "ports" not in d


class TestK8sDeployment:
    def test_basic(self):
        dep = K8sDeployment(
            name="myapp",
            containers=[Container(name="app", image="myapp:latest")],
        )
        d = dep.to_dict()
        assert d["apiVersion"] == "apps/v1"
        assert d["kind"] == "Deployment"
        assert d["metadata"]["name"] == "myapp"
        assert d["spec"]["replicas"] == 2

    def test_custom_replicas(self):
        dep = K8sDeployment(name="myapp", replicas=5)
        d = dep.to_dict()
        assert d["spec"]["replicas"] == 5

    def test_custom_namespace(self):
        dep = K8sDeployment(name="myapp", namespace="staging")
        d = dep.to_dict()
        assert d["metadata"]["namespace"] == "staging"

    def test_labels(self):
        dep = K8sDeployment(name="myapp", labels={"app": "myapp", "tier": "backend"})
        d = dep.to_dict()
        assert d["metadata"]["labels"]["tier"] == "backend"
        assert d["spec"]["selector"]["matchLabels"]["app"] == "myapp"

    def test_default_labels(self):
        dep = K8sDeployment(name="myapp")
        d = dep.to_dict()
        assert d["metadata"]["labels"]["app"] == "myapp"


class TestK8sService:
    def test_basic(self):
        svc = K8sService(name="myapp")
        d = svc.to_dict()
        assert d["apiVersion"] == "v1"
        assert d["kind"] == "Service"
        assert d["spec"]["type"] == "ClusterIP"
        assert d["spec"]["ports"][0]["port"] == 80
        assert d["spec"]["ports"][0]["targetPort"] == 8000

    def test_load_balancer(self):
        svc = K8sService(name="myapp", service_type="LoadBalancer")
        d = svc.to_dict()
        assert d["spec"]["type"] == "LoadBalancer"

    def test_custom_ports(self):
        svc = K8sService(name="myapp", port=8080, target_port=3000)
        d = svc.to_dict()
        assert d["spec"]["ports"][0]["port"] == 8080
        assert d["spec"]["ports"][0]["targetPort"] == 3000


class TestK8sIngress:
    def test_basic(self):
        ing = K8sIngress(name="myapp", host="api.example.com",
                         service_name="myapp")
        d = ing.to_dict()
        assert d["kind"] == "Ingress"
        assert d["spec"]["rules"][0]["host"] == "api.example.com"

    def test_tls(self):
        ing = K8sIngress(name="myapp", host="api.example.com", tls=True)
        d = ing.to_dict()
        assert "tls" in d["spec"]
        assert d["spec"]["tls"][0]["hosts"] == ["api.example.com"]

    def test_no_tls(self):
        ing = K8sIngress(name="myapp", host="api.example.com")
        d = ing.to_dict()
        assert "tls" not in d["spec"]

    def test_annotations(self):
        ing = K8sIngress(name="myapp", host="api.example.com",
                         annotations={"nginx.ingress.kubernetes.io/rewrite-target": "/"})
        d = ing.to_dict()
        assert "annotations" in d["metadata"]

    def test_default_service_name(self):
        ing = K8sIngress(name="myapp", host="api.example.com")
        d = ing.to_dict()
        backend = d["spec"]["rules"][0]["http"]["paths"][0]["backend"]
        assert backend["service"]["name"] == "myapp"


class TestK8sHPA:
    def test_basic(self):
        hpa = K8sHPA(name="myapp-hpa", target_deployment="myapp")
        d = hpa.to_dict()
        assert d["kind"] == "HorizontalPodAutoscaler"
        assert d["spec"]["minReplicas"] == 2
        assert d["spec"]["maxReplicas"] == 10

    def test_custom_replicas(self):
        hpa = K8sHPA(name="myapp-hpa", min_replicas=1, max_replicas=20)
        d = hpa.to_dict()
        assert d["spec"]["minReplicas"] == 1
        assert d["spec"]["maxReplicas"] == 20

    def test_cpu_target(self):
        hpa = K8sHPA(name="myapp-hpa", target_cpu_utilization=80)
        d = hpa.to_dict()
        metric = d["spec"]["metrics"][0]
        assert metric["resource"]["target"]["averageUtilization"] == 80

    def test_target_ref(self):
        hpa = K8sHPA(name="myapp-hpa", target_deployment="myapp")
        d = hpa.to_dict()
        ref = d["spec"]["scaleTargetRef"]
        assert ref["kind"] == "Deployment"
        assert ref["name"] == "myapp"


class TestGenerateAppDeployment:
    def test_returns_deployment(self):
        dep = generate_app_deployment()
        assert isinstance(dep, K8sDeployment)

    def test_has_container(self):
        dep = generate_app_deployment()
        assert len(dep.containers) == 1

    def test_has_probes(self):
        dep = generate_app_deployment()
        c = dep.containers[0]
        assert c.liveness_probe is not None
        assert c.readiness_probe is not None
        assert c.liveness_probe.path == "/healthz"
        assert c.readiness_probe.path == "/readyz"

    def test_custom_image(self):
        dep = generate_app_deployment(image="myregistry.io/myapp:v2")
        assert dep.containers[0].image == "myregistry.io/myapp:v2"

    def test_custom_replicas(self):
        dep = generate_app_deployment(replicas=5)
        assert dep.replicas == 5

    def test_env_vars(self):
        dep = generate_app_deployment()
        env_names = {e.name for e in dep.containers[0].env}
        assert "APP_ENV" in env_names
        assert "API_PORT" in env_names

    def test_labels(self):
        dep = generate_app_deployment(app_name="myapp")
        assert dep.labels["app"] == "myapp"
        assert dep.labels["tier"] == "backend"


class TestGenerateAppService:
    def test_returns_service(self):
        svc = generate_app_service()
        assert isinstance(svc, K8sService)

    def test_default_ports(self):
        svc = generate_app_service()
        assert svc.port == 80
        assert svc.target_port == 8000

    def test_custom_type(self):
        svc = generate_app_service(service_type="LoadBalancer")
        assert svc.service_type == "LoadBalancer"


class TestGenerateAppHpa:
    def test_returns_hpa(self):
        hpa = generate_app_hpa()
        assert isinstance(hpa, K8sHPA)

    def test_name_suffix(self):
        hpa = generate_app_hpa(app_name="myapp")
        assert hpa.name == "myapp-hpa"

    def test_targets_deployment(self):
        hpa = generate_app_hpa(app_name="myapp")
        assert hpa.target_deployment == "myapp"


class TestRenderYamlManifest:
    def test_simple_dict(self):
        yaml = render_yaml_manifest({"name": "test", "replicas": 2})
        assert "name: test" in yaml
        assert "replicas: 2" in yaml

    def test_nested_dict(self):
        yaml = render_yaml_manifest({"metadata": {"name": "test"}})
        assert "metadata:" in yaml
        assert "  name: test" in yaml

    def test_list(self):
        yaml = render_yaml_manifest({"items": ["a", "b", "c"]})
        assert "items:" in yaml
        assert "  - a" in yaml

    def test_bool_values(self):
        yaml = render_yaml_manifest({"enabled": True, "debug": False})
        assert "enabled: true" in yaml
        assert "debug: false" in yaml

    def test_deployment_manifest(self):
        dep = generate_app_deployment()
        yaml = render_yaml_manifest(dep.to_dict())
        assert "apiVersion: apps/v1" in yaml
        assert "kind: Deployment" in yaml
        assert len(yaml) > 100
