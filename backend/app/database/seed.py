from __future__ import annotations

import argparse
import getpass
import sys
import uuid
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.hashing import hash_password
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.models import Organization, Permission, Role, RolePermission, User, UserRole

ROLE_DEFINITIONS: Dict[str, dict] = {
    "research_analyst": {
        "display_name": "Research Analyst",
        "description": "Runs multi-agent workflows, analyzes uploaded documents, generates and exports research reports.",
        "permissions": [
            "research:run",
            "research:view",
            "documents:upload",
            "documents:view",
            "documents:search",
            "reports:create",
            "reports:export",
            "reports:share",
            "analytics:research",
            "memory:manage",
        ],
    },
    "researcher": {
        "display_name": "Researcher",
        "description": "Manages personal research library, semantic document search, RAG Q&A, notes, and summaries.",
        "permissions": [
            "research:run",
            "research:view",
            "documents:upload",
            "documents:view",
            "documents:search",
            "notes:manage",
            "reports:create",
            "reports:export",
            "analytics:personal",
            "memory:manage",
        ],
    },
    "team_manager": {
        "display_name": "Team Manager",
        "description": "Oversees teams, assigns research tasks, reviews/approves reports, and monitors team analytics.",
        "permissions": [
            "research:run",
            "research:view",
            "documents:upload",
            "documents:view",
            "documents:search",
            "reports:create",
            "reports:export",
            "reports:share",
            "reports:approve",
            "teams:manage",
            "tasks:assign",
            "analytics:team",
            "memory:manage",
        ],
    },
    "administrator": {
        "display_name": "Administrator",
        "description": "Full platform governance, user & role management, security monitoring, audit logs, and system config.",
        "permissions": [
            "research:run",
            "research:view",
            "documents:upload",
            "documents:view",
            "documents:search",
            "notes:manage",
            "reports:create",
            "reports:export",
            "reports:share",
            "reports:approve",
            "teams:manage",
            "tasks:assign",
            "analytics:research",
            "analytics:personal",
            "analytics:team",
            "analytics:platform",
            "memory:manage",
            "admin:manage",
            "users:manage",
            "roles:manage",
            "security:view",
            "audit:view",
            "system:configure",
        ],
    },
}

PERMISSION_DESCRIPTIONS: Dict[str, str] = {
    "research:run": "Execute AI research queries and multi-agent workflows",
    "research:view": "View research history and task outputs",
    "documents:upload": "Upload PDF, DOCX, TXT, and CSV documents",
    "documents:view": "View accessible documents and metadata",
    "documents:search": "Perform semantic and hybrid search across documents",
    "notes:manage": "Create, edit, and delete personal research notes",
    "reports:create": "Generate and edit structured research reports",
    "reports:export": "Export reports to PDF and DOCX",
    "reports:share": "Share reports with authorized users or teams",
    "reports:approve": "Review and approve or reject team reports",
    "teams:manage": "Create teams and manage team members",
    "tasks:assign": "Assign research tasks to team members",
    "analytics:research": "View research analyst performance analytics",
    "analytics:personal": "View personal researcher library and retrieval analytics",
    "analytics:team": "View team productivity and quality analytics",
    "analytics:platform": "View platform-wide API, token, and health analytics",
    "memory:manage": "Manage persistent conversation memory records",
    "admin:manage": "Access platform administration workspace",
    "users:manage": "Activate, deactivate, and manage platform users",
    "roles:manage": "Modify user roles and permissions",
    "security:view": "Monitor security events, sessions, and blocked requests",
    "audit:view": "Inspect system-wide audit logs",
    "system:configure": "Configure LLM providers, search providers, and vector store settings",
}


def seed_roles_and_permissions(db: Session) -> None:
    """Idempotently seed RBAC roles, permissions, and default organization."""
    existing_perms = {
        p.code: p for p in db.execute(select(Permission)).scalars().all()
    }
    for code, desc in PERMISSION_DESCRIPTIONS.items():
        if code not in existing_perms:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            existing_perms[code] = perm
    db.flush()

    existing_roles = {r.name: r for r in db.execute(select(Role)).scalars().all()}
    for role_name, cfg in ROLE_DEFINITIONS.items():
        role = existing_roles.get(role_name)
        if not role:
            role = Role(
                name=role_name,
                display_name=cfg["display_name"],
                description=cfg["description"],
            )
            db.add(role)
            db.flush()
            existing_roles[role_name] = role

        current_perm_ids = {
            rp.permission_id
            for rp in db.execute(
                select(RolePermission).where(RolePermission.role_id == role.id)
            )
            .scalars()
            .all()
        }
        for perm_code in cfg["permissions"]:
            perm = existing_perms[perm_code]
            if perm.id not in current_perm_ids:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    default_org = db.execute(
        select(Organization).where(Organization.slug == "default-workspace")
    ).scalar_one_or_none()
    if not default_org:
        db.add(Organization(name="Default Research Organization", slug="default-workspace"))

    db.commit()


def provision_administrator(
    db: Session,
    email: str,
    full_name: str,
    password: str,
    organization_name: str = "Platform Administration",
    provision_secret: str = "",
) -> User:
    """Securely provision an Administrator user after validating provisioning secret."""
    settings = get_settings()
    if provision_secret != settings.admin_provision_secret:
        raise PermissionError("Invalid ADMIN_PROVISION_SECRET; administrator provisioning rejected.")

    if len(password) < 12:
        raise ValueError("Administrator password must be at least 12 characters long.")

    seed_roles_and_permissions(db)

    normalized_email = email.strip().lower()
    existing_user = db.execute(
        select(User).where(User.email == normalized_email)
    ).scalar_one_or_none()
    if existing_user:
        raise ValueError(f"User with email {normalized_email} already exists.")

    slug = (
        "".join(ch.lower() if ch.isalnum() else "-" for ch in organization_name)
        .strip("-")
        or f"org-{uuid.uuid4().hex[:8]}"
    )
    org = db.execute(select(Organization).where(Organization.slug == slug)).scalar_one_or_none()
    if not org:
        org = Organization(name=organization_name.strip(), slug=slug)
        db.add(org)
        db.flush()

    admin_role = db.execute(select(Role).where(Role.name == "administrator")).scalar_one()

    user = User(
        organization_id=org.id,
        full_name=full_name.strip(),
        email=normalized_email,
        password_hash=hash_password(password),
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=admin_role.id))
    db.commit()
    db.refresh(user)
    return user


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ResearchIQ Database Seeder & Admin Provisioner")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("seed", help="Seed roles, permissions, and default organization")

    prov = subparsers.add_parser(
        "provision-admin", help="Securely provision an Administrator account"
    )
    prov.add_argument("--email", required=True)
    prov.add_argument("--name", required=True)
    prov.add_argument("--org", default="Platform Administration")
    prov.add_argument("--secret", default=None, help="Matches ADMIN_PROVISION_SECRET env var")
    prov.add_argument("--password", default=None, help="Admin password (prompted if omitted)")

    args = parser.parse_args(argv)
    db = SessionLocal()
    try:
        if args.command == "seed":
            seed_roles_and_permissions(db)
            print("Seeded roles, permissions, and default organization successfully.")
            return 0
        if args.command == "provision-admin":
            secret = args.secret or getpass.getpass("ADMIN_PROVISION_SECRET: ")
            password = args.password or getpass.getpass("Administrator password (min 12 chars): ")
            user = provision_administrator(
                db=db,
                email=args.email,
                full_name=args.name,
                password=password,
                organization_name=args.org,
                provision_secret=secret,
            )
            print(f"Provisioned Administrator account: {user.email} (id={user.id})")
            return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
