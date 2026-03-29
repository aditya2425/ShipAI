"""Tests for Terraform configuration generator."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.deploy.terraform import (
    TerraformVariable, TerraformOutput, TerraformResource,
    TerraformConfig, generate_ecs_config, generate_tfvars,
    _tf_value,
)


class TestTerraformVariable:
    def test_basic_string(self):
        v = TerraformVariable(name="region", default="us-east-1")
        rendered = v.render()
        assert 'variable "region"' in rendered
        assert 'default     = "us-east-1"' in rendered

    def test_number_type(self):
        v = TerraformVariable(name="port", type="number", default="8000")
        rendered = v.render()
        assert "type        = number" in rendered
        assert "default     = 8000" in rendered

    def test_bool_type(self):
        v = TerraformVariable(name="enabled", type="bool", default="true")
        rendered = v.render()
        assert "default     = true" in rendered

    def test_description(self):
        v = TerraformVariable(name="region", description="AWS region")
        rendered = v.render()
        assert 'description = "AWS region"' in rendered

    def test_sensitive(self):
        v = TerraformVariable(name="secret", sensitive=True)
        rendered = v.render()
        assert "sensitive   = true" in rendered

    def test_no_default(self):
        v = TerraformVariable(name="image_uri")
        rendered = v.render()
        assert "default" not in rendered


class TestTerraformOutput:
    def test_basic(self):
        o = TerraformOutput(name="vpc_id", value="aws_vpc.main.id")
        rendered = o.render()
        assert 'output "vpc_id"' in rendered
        assert "value       = aws_vpc.main.id" in rendered

    def test_with_description(self):
        o = TerraformOutput(name="vpc_id", value="aws_vpc.main.id", description="VPC ID")
        rendered = o.render()
        assert 'description = "VPC ID"' in rendered


class TestTerraformResource:
    def test_basic(self):
        r = TerraformResource(
            resource_type="aws_vpc", name="main",
            attributes={"cidr_block": "10.0.0.0/16"},
        )
        rendered = r.render()
        assert 'resource "aws_vpc" "main"' in rendered
        assert '"10.0.0.0/16"' in rendered

    def test_nested_dict(self):
        r = TerraformResource(
            resource_type="aws_ecs_cluster", name="main",
            attributes={
                "name": "my-cluster",
                "setting": {"name": "containerInsights", "value": "enabled"},
            },
        )
        rendered = r.render()
        assert "setting {" in rendered
        assert "containerInsights" in rendered

    def test_depends_on(self):
        r = TerraformResource(
            resource_type="aws_ecs_service", name="app",
            depends_on=["aws_ecs_task_definition.app"],
        )
        rendered = r.render()
        assert "depends_on" in rendered
        assert "aws_ecs_task_definition.app" in rendered

    def test_bool_attribute(self):
        r = TerraformResource(
            resource_type="aws_vpc", name="main",
            attributes={"enable_dns_support": True},
        )
        rendered = r.render()
        assert "true" in rendered

    def test_int_attribute(self):
        r = TerraformResource(
            resource_type="aws_ecs_task_definition", name="app",
            attributes={"cpu": 256, "memory": 512},
        )
        rendered = r.render()
        assert "256" in rendered
        assert "512" in rendered


class TestTfValue:
    def test_bool_true(self):
        assert _tf_value(True) == "true"

    def test_bool_false(self):
        assert _tf_value(False) == "false"

    def test_int(self):
        assert _tf_value(42) == "42"

    def test_string(self):
        assert _tf_value("hello") == '"hello"'

    def test_terraform_reference(self):
        assert _tf_value("aws_vpc.main.id") == "aws_vpc.main.id"
        assert _tf_value("var.region") == "var.region"
        assert _tf_value("local.name") == "local.name"
        assert _tf_value("data.aws_ami.latest") == "data.aws_ami.latest"


class TestTerraformConfig:
    def test_render_provider_aws(self):
        config = TerraformConfig(provider="aws", region="us-west-2")
        rendered = config.render_provider()
        assert "hashicorp/aws" in rendered
        assert "provider" in rendered
        assert "var.region" in rendered

    def test_render_provider_google(self):
        config = TerraformConfig(provider="google")
        rendered = config.render_provider()
        assert "hashicorp/google" in rendered

    def test_render_provider_azure(self):
        config = TerraformConfig(provider="azurerm")
        rendered = config.render_provider()
        assert "hashicorp/azurerm" in rendered

    def test_render_variables(self):
        config = TerraformConfig(variables=[
            TerraformVariable(name="region", default="us-east-1"),
            TerraformVariable(name="app_name", default="myapp"),
        ])
        rendered = config.render_variables()
        assert 'variable "region"' in rendered
        assert 'variable "app_name"' in rendered

    def test_render_resources(self):
        config = TerraformConfig(resources=[
            TerraformResource(resource_type="aws_vpc", name="main",
                              attributes={"cidr_block": "10.0.0.0/16"}),
        ])
        rendered = config.render_resources()
        assert 'resource "aws_vpc" "main"' in rendered

    def test_render_outputs(self):
        config = TerraformConfig(outputs=[
            TerraformOutput(name="vpc_id", value="aws_vpc.main.id"),
        ])
        rendered = config.render_outputs()
        assert 'output "vpc_id"' in rendered

    def test_render_all(self):
        config = TerraformConfig(
            variables=[TerraformVariable(name="region")],
            resources=[TerraformResource(resource_type="aws_vpc", name="main")],
            outputs=[TerraformOutput(name="vpc_id", value="aws_vpc.main.id")],
        )
        rendered = config.render_all()
        assert "terraform {" in rendered
        assert "variable" in rendered
        assert "resource" in rendered
        assert "output" in rendered

    def test_render_all_empty(self):
        config = TerraformConfig()
        rendered = config.render_all()
        assert "terraform {" in rendered
        assert "provider" in rendered

    def test_required_version(self):
        config = TerraformConfig()
        rendered = config.render_provider()
        assert ">= 1.5.0" in rendered


class TestGenerateEcsConfig:
    def test_returns_config(self):
        config = generate_ecs_config()
        assert isinstance(config, TerraformConfig)

    def test_has_variables(self):
        config = generate_ecs_config()
        names = {v.name for v in config.variables}
        assert "region" in names
        assert "app_name" in names
        assert "container_port" in names
        assert "image_uri" in names

    def test_has_resources(self):
        config = generate_ecs_config()
        types = {r.resource_type for r in config.resources}
        assert "aws_vpc" in types
        assert "aws_ecs_cluster" in types
        assert "aws_ecs_service" in types
        assert "aws_ecs_task_definition" in types
        assert "aws_security_group" in types

    def test_has_outputs(self):
        config = generate_ecs_config()
        names = {o.name for o in config.outputs}
        assert "cluster_name" in names
        assert "service_name" in names
        assert "vpc_id" in names

    def test_custom_app_name(self):
        config = generate_ecs_config(app_name="myapp")
        # Check VPC uses custom name
        vpc = next(r for r in config.resources if r.resource_type == "aws_vpc")
        assert "myapp" in str(vpc.attributes.get("tags", {}))

    def test_custom_region(self):
        config = generate_ecs_config(region="eu-west-1")
        region_var = next(v for v in config.variables if v.name == "region")
        assert region_var.default == "eu-west-1"

    def test_custom_port(self):
        config = generate_ecs_config(container_port=3000)
        port_var = next(v for v in config.variables if v.name == "container_port")
        assert port_var.default == "3000"

    def test_custom_cpu_memory(self):
        config = generate_ecs_config(cpu=512, memory=1024)
        task_def = next(r for r in config.resources
                        if r.resource_type == "aws_ecs_task_definition")
        assert task_def.attributes["cpu"] == 512
        assert task_def.attributes["memory"] == 1024

    def test_renders_valid_hcl(self):
        config = generate_ecs_config()
        rendered = config.render_all()
        assert len(rendered) > 500
        assert "terraform {" in rendered

    def test_provider_is_aws(self):
        config = generate_ecs_config()
        assert config.provider == "aws"

    def test_two_subnets(self):
        config = generate_ecs_config()
        subnets = [r for r in config.resources if r.resource_type == "aws_subnet"]
        assert len(subnets) == 2

    def test_ecs_service_depends_on_task(self):
        config = generate_ecs_config()
        service = next(r for r in config.resources
                       if r.resource_type == "aws_ecs_service")
        assert len(service.depends_on) > 0


class TestGenerateTfvars:
    def test_basic(self):
        content = generate_tfvars({"region": "us-east-1", "app_name": "myapp"})
        assert 'region = "us-east-1"' in content
        assert 'app_name = "myapp"' in content

    def test_integer_value(self):
        content = generate_tfvars({"port": 8000})
        assert "port = 8000" in content

    def test_bool_value(self):
        content = generate_tfvars({"enabled": True})
        assert "enabled = true" in content

    def test_ends_with_newline(self):
        content = generate_tfvars({"key": "value"})
        assert content.endswith("\n")
