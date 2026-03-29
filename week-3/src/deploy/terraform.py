"""Terraform configuration generator for cloud deployment."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TerraformVariable:
    """A Terraform variable definition."""
    name: str
    type: str = "string"
    default: str = ""
    description: str = ""
    sensitive: bool = False

    def render(self) -> str:
        lines = [f'variable "{self.name}" {{']
        lines.append(f'  type        = {self.type}')
        if self.description:
            lines.append(f'  description = "{self.description}"')
        if self.default:
            if self.type == "number":
                lines.append(f'  default     = {self.default}')
            elif self.type == "bool":
                lines.append(f'  default     = {self.default}')
            else:
                lines.append(f'  default     = "{self.default}"')
        if self.sensitive:
            lines.append('  sensitive   = true')
        lines.append("}")
        return "\n".join(lines)


@dataclass
class TerraformOutput:
    """A Terraform output definition."""
    name: str
    value: str
    description: str = ""

    def render(self) -> str:
        lines = [f'output "{self.name}" {{']
        lines.append(f'  value       = {self.value}')
        if self.description:
            lines.append(f'  description = "{self.description}"')
        lines.append("}")
        return "\n".join(lines)


@dataclass
class TerraformResource:
    """A Terraform resource block."""
    resource_type: str
    name: str
    attributes: dict = field(default_factory=dict)
    depends_on: list[str] = field(default_factory=list)

    def render(self) -> str:
        lines = [f'resource "{self.resource_type}" "{self.name}" {{']
        for key, value in self.attributes.items():
            if isinstance(value, dict):
                lines.append(f"  {key} {{")
                for k, v in value.items():
                    lines.append(f'    {k} = {_tf_value(v)}')
                lines.append("  }")
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        lines.append(f"  {key} {{")
                        for k, v in item.items():
                            lines.append(f'    {k} = {_tf_value(v)}')
                        lines.append("  }")
                    else:
                        lines.append(f'  {key} = {_tf_value(item)}')
            else:
                lines.append(f'  {key} = {_tf_value(value)}')
        if self.depends_on:
            deps = ", ".join(self.depends_on)
            lines.append(f'  depends_on = [{deps}]')
        lines.append("}")
        return "\n".join(lines)


def _tf_value(value) -> str:
    """Format a value for Terraform HCL."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str) and (value.startswith("var.") or value.startswith("aws_")
                                    or value.startswith("google_") or value.startswith("azurerm_")
                                    or value.startswith("local.") or value.startswith("data.")):
        return value
    return f'"{value}"'


@dataclass
class TerraformConfig:
    """Complete Terraform configuration."""
    provider: str = "aws"
    region: str = "us-east-1"
    variables: list[TerraformVariable] = field(default_factory=list)
    resources: list[TerraformResource] = field(default_factory=list)
    outputs: list[TerraformOutput] = field(default_factory=list)

    def render_provider(self) -> str:
        """Render the provider block."""
        lines = [
            'terraform {',
            '  required_version = ">= 1.5.0"',
            '  required_providers {',
            f'    {self.provider} = {{',
        ]
        if self.provider == "aws":
            lines.append('      source  = "hashicorp/aws"')
            lines.append('      version = "~> 5.0"')
        elif self.provider == "google":
            lines.append('      source  = "hashicorp/google"')
            lines.append('      version = "~> 5.0"')
        elif self.provider == "azurerm":
            lines.append('      source  = "hashicorp/azurerm"')
            lines.append('      version = "~> 3.0"')
        lines.extend(['    }', '  }', '}', ''])
        lines.append(f'provider "{self.provider}" {{')
        lines.append(f'  region = var.region')
        lines.append('}')
        return "\n".join(lines)

    def render_variables(self) -> str:
        return "\n\n".join(v.render() for v in self.variables)

    def render_resources(self) -> str:
        return "\n\n".join(r.render() for r in self.resources)

    def render_outputs(self) -> str:
        return "\n\n".join(o.render() for o in self.outputs)

    def render_all(self) -> str:
        sections = [self.render_provider()]
        if self.variables:
            sections.append(self.render_variables())
        if self.resources:
            sections.append(self.render_resources())
        if self.outputs:
            sections.append(self.render_outputs())
        return "\n\n".join(sections) + "\n"


# ── AWS ECS preset ─────────────────────────────────────────────

def generate_ecs_config(
    app_name: str = "shipai",
    region: str = "us-east-1",
    container_port: int = 8000,
    cpu: int = 256,
    memory: int = 512,
) -> TerraformConfig:
    """Generate Terraform config for AWS ECS Fargate deployment."""
    variables = [
        TerraformVariable(
            name="region", default=region,
            description="AWS region",
        ),
        TerraformVariable(
            name="app_name", default=app_name,
            description="Application name",
        ),
        TerraformVariable(
            name="container_port", type="number",
            default=str(container_port),
            description="Container port",
        ),
        TerraformVariable(
            name="image_uri",
            description="Docker image URI",
        ),
        TerraformVariable(
            name="environment", default="production",
            description="Deployment environment",
        ),
    ]

    resources = [
        # VPC
        TerraformResource(
            resource_type="aws_vpc",
            name="main",
            attributes={
                "cidr_block": "10.0.0.0/16",
                "enable_dns_support": True,
                "enable_dns_hostnames": True,
                "tags": {"Name": f"{app_name}-vpc"},
            },
        ),
        # Subnets
        TerraformResource(
            resource_type="aws_subnet",
            name="public_a",
            attributes={
                "vpc_id": "aws_vpc.main.id",
                "cidr_block": "10.0.1.0/24",
                "availability_zone": f"{region}a",
                "map_public_ip_on_launch": True,
                "tags": {"Name": f"{app_name}-public-a"},
            },
        ),
        TerraformResource(
            resource_type="aws_subnet",
            name="public_b",
            attributes={
                "vpc_id": "aws_vpc.main.id",
                "cidr_block": "10.0.2.0/24",
                "availability_zone": f"{region}b",
                "map_public_ip_on_launch": True,
                "tags": {"Name": f"{app_name}-public-b"},
            },
        ),
        # Security Group
        TerraformResource(
            resource_type="aws_security_group",
            name="ecs",
            attributes={
                "vpc_id": "aws_vpc.main.id",
                "name": f"{app_name}-ecs-sg",
                "ingress": [
                    {"from_port": container_port, "to_port": container_port,
                     "protocol": "tcp", "cidr_blocks": '["0.0.0.0/0"]'},
                ],
                "egress": [
                    {"from_port": 0, "to_port": 0,
                     "protocol": "-1", "cidr_blocks": '["0.0.0.0/0"]'},
                ],
            },
        ),
        # ECS Cluster
        TerraformResource(
            resource_type="aws_ecs_cluster",
            name="main",
            attributes={
                "name": f"{app_name}-cluster",
                "setting": {"name": "containerInsights", "value": "enabled"},
            },
        ),
        # CloudWatch Log Group
        TerraformResource(
            resource_type="aws_cloudwatch_log_group",
            name="app",
            attributes={
                "name": f"/ecs/{app_name}",
                "retention_in_days": 30,
            },
        ),
        # ECS Task Definition
        TerraformResource(
            resource_type="aws_ecs_task_definition",
            name="app",
            attributes={
                "family": app_name,
                "network_mode": "awsvpc",
                "requires_compatibilities": '["FARGATE"]',
                "cpu": cpu,
                "memory": memory,
                "execution_role_arn": "aws_iam_role.ecs_execution.arn",
                "task_role_arn": "aws_iam_role.ecs_task.arn",
            },
        ),
        # ECS Service
        TerraformResource(
            resource_type="aws_ecs_service",
            name="app",
            attributes={
                "name": app_name,
                "cluster": "aws_ecs_cluster.main.id",
                "task_definition": "aws_ecs_task_definition.app.arn",
                "desired_count": 2,
                "launch_type": "FARGATE",
                "network_configuration": {
                    "subnets": '["aws_subnet.public_a.id", "aws_subnet.public_b.id"]',
                    "security_groups": '["aws_security_group.ecs.id"]',
                    "assign_public_ip": True,
                },
            },
            depends_on=["aws_ecs_task_definition.app"],
        ),
    ]

    outputs = [
        TerraformOutput(
            name="cluster_name",
            value="aws_ecs_cluster.main.name",
            description="ECS cluster name",
        ),
        TerraformOutput(
            name="service_name",
            value="aws_ecs_service.app.name",
            description="ECS service name",
        ),
        TerraformOutput(
            name="vpc_id",
            value="aws_vpc.main.id",
            description="VPC ID",
        ),
    ]

    return TerraformConfig(
        provider="aws",
        region=region,
        variables=variables,
        resources=resources,
        outputs=outputs,
    )


def generate_tfvars(variables: dict[str, str]) -> str:
    """Generate terraform.tfvars content."""
    lines = []
    for key, value in variables.items():
        if isinstance(value, bool):
            lines.append(f'{key} = {"true" if value else "false"}')
        elif isinstance(value, (int, float)):
            lines.append(f'{key} = {value}')
        else:
            lines.append(f'{key} = "{value}"')
    return "\n".join(lines) + "\n"
