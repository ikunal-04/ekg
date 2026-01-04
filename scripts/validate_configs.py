#!/usr/bin/env python3
"""Script to validate configuration files for gaps and issues."""

import sys
import yaml
from pathlib import Path
from typing import Dict, List, Set, Tuple


def validate_docker_compose(file_path: Path) -> Tuple[bool, List[str]]:
    """Validate docker-compose.yml file."""
    errors = []
    warnings = []
    
    try:
        with open(file_path, 'r') as f:
            data = yaml.safe_load(f)
    except Exception as e:
        return False, [f"Failed to parse YAML: {e}"]
    
    if not data or 'services' not in data:
        errors.append("No 'services' section found")
        return False, errors
    
    services = data.get('services', {})
    service_names = set(services.keys())
    
    # Check for missing dependencies
    for service_name, service_config in services.items():
        depends_on = service_config.get('depends_on', [])
        if isinstance(depends_on, list):
            for dep in depends_on:
                if dep not in service_names:
                    warnings.append(f"Service '{service_name}' depends on '{dep}' which is not defined")
        
        # Check environment variables for service URLs
        env_vars = service_config.get('environment', [])
        if isinstance(env_vars, list):
            env_dict = {}
            for env in env_vars:
                if isinstance(env, str) and '=' in env:
                    key, value = env.split('=', 1)
                    env_dict[key] = value
            env_vars = env_dict
        
        # Check for database URLs pointing to undefined services
        db_url = env_vars.get('DATABASE_URL', '')
        if db_url:
            # Extract database name from URL
            db_name = db_url.split('@')[-1].split(':')[0] if '@' in db_url else ''
            if db_name and db_name not in service_names:
                warnings.append(f"Service '{service_name}' references database '{db_name}' which may not exist")
    
    return len(errors) == 0, errors + warnings


def validate_teams(file_path: Path) -> Tuple[bool, List[str]]:
    """Validate teams.yaml file."""
    errors = []
    warnings = []
    
    try:
        with open(file_path, 'r') as f:
            data = yaml.safe_load(f)
    except Exception as e:
        return False, [f"Failed to parse YAML: {e}"]
    
    if not data or 'teams' not in data:
        errors.append("No 'teams' section found")
        return False, errors
    
    teams = data.get('teams', [])
    team_names = set()
    owned_resources = set()
    
    for team in teams:
        team_name = team.get('name', '')
        if not team_name:
            errors.append("Team missing 'name' field")
            continue
        
        if team_name in team_names:
            errors.append(f"Duplicate team name: {team_name}")
        team_names.add(team_name)
        
        # Check required fields
        if not team.get('lead'):
            warnings.append(f"Team '{team_name}' missing 'lead' field")
        
        # Collect owned resources
        owns = team.get('owns', [])
        for resource in owns:
            if resource in owned_resources:
                warnings.append(f"Resource '{resource}' owned by multiple teams")
            owned_resources.add(resource)
    
    return len(errors) == 0, errors + warnings


def validate_kubernetes(file_path: Path) -> Tuple[bool, List[str]]:
    """Validate k8s-deployments.yaml file."""
    errors = []
    warnings = []
    
    try:
        with open(file_path, 'r') as f:
            documents = list(yaml.safe_load_all(f))
    except Exception as e:
        return False, [f"Failed to parse YAML: {e}"]
    
    if not documents:
        errors.append("No YAML documents found")
        return False, errors
    
    deployments = {}
    services = {}
    
    for doc in documents:
        if not doc:
            continue
        
        kind = doc.get('kind', '')
        metadata = doc.get('metadata', {})
        name = metadata.get('name', '')
        
        if not name:
            errors.append(f"Resource missing 'name' in metadata")
            continue
        
        if kind == 'Deployment':
            if name in deployments:
                warnings.append(f"Duplicate deployment: {name}")
            deployments[name] = doc
        elif kind == 'Service':
            if name in services:
                warnings.append(f"Duplicate service: {name}")
            services[name] = doc
    
    # Check for deployments without corresponding services
    for dep_name in deployments:
        if dep_name not in services:
            warnings.append(f"Deployment '{dep_name}' has no corresponding Service")
    
    return len(errors) == 0, errors + warnings


def main():
    """Main validation function."""
    data_dir = Path("data")
    
    if not data_dir.exists():
        print(f"✗ Data directory not found: {data_dir}")
        sys.exit(1)
    
    all_errors = []
    all_warnings = []
    
    # Validate docker-compose.yml
    docker_file = data_dir / "docker-compose.yml"
    if docker_file.exists():
        print(f"Validating {docker_file}...")
        valid, issues = validate_docker_compose(docker_file)
        errors = [i for i in issues if i.startswith("✗") or "error" in i.lower()]
        warnings = [i for i in issues if i not in errors]
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        if valid and not errors:
            print(f"  ✓ Valid")
        else:
            for issue in issues:
                print(f"  {'⚠' if issue in warnings else '✗'} {issue}")
    else:
        print(f"⚠ {docker_file} not found")
    
    # Validate teams.yaml
    teams_file = data_dir / "teams.yaml"
    if teams_file.exists():
        print(f"\nValidating {teams_file}...")
        valid, issues = validate_teams(teams_file)
        errors = [i for i in issues if i.startswith("✗") or "error" in i.lower()]
        warnings = [i for i in issues if i not in errors]
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        if valid and not errors:
            print(f"  ✓ Valid")
        else:
            for issue in issues:
                print(f"  {'⚠' if issue in warnings else '✗'} {issue}")
    else:
        print(f"\n⚠ {teams_file} not found")
    
    # Validate k8s-deployments.yaml (optional)
    k8s_file = data_dir / "k8s-deployments.yaml"
    if k8s_file.exists():
        print(f"\nValidating {k8s_file}...")
        valid, issues = validate_kubernetes(k8s_file)
        errors = [i for i in issues if i.startswith("✗") or "error" in i.lower()]
        warnings = [i for i in issues if i not in errors]
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        if valid and not errors:
            print(f"  ✓ Valid")
        else:
            for issue in issues:
                print(f"  {'⚠' if issue in warnings else '✗'} {issue}")
    else:
        print(f"\nℹ {k8s_file} not found (optional)")
    
    # Summary
    print("\n" + "="*60)
    if all_errors:
        print(f"✗ Validation failed: {len(all_errors)} error(s), {len(all_warnings)} warning(s)")
        sys.exit(1)
    elif all_warnings:
        print(f"⚠ Validation passed with {len(all_warnings)} warning(s)")
    else:
        print("✓ All configuration files are valid!")
    print("="*60)


if __name__ == "__main__":
    main()

