import traceback
import yaml
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from sqlalchemy import text

from models.role_model import Role, RoleCreate, RoleUpdate, Permission, RolePermission
from models.audit_model import AuditLog
from services.token_service import TokenService
from config.database_config import get_db
from fastapi.security import OAuth2PasswordBearer
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/roles", tags=["roles"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def require_admin(token: str = Depends(oauth2_scheme)):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    role = payload.get("role", "")
    if role == "admin":
        return payload
    raise HTTPException(status_code=403, detail="Admin access required")


@router.get("/", response_model=List[dict])
async def list_roles(
    db: Session = Depends(get_db),
    payload: dict = Depends(require_admin)
):
    roles = db.query(Role).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "description": r.description,
            "permissions": [p.name for p in r.permissions],
            "created_at": r.created_at.isoformat()
        }
        for r in roles
    ]


@router.post("/", response_model=dict, status_code=status.HTTP_201_CREATED)
async def create_role(
    role_data: RoleCreate,
    request: Request,
    db: Session = Depends(get_db),
    payload: dict = Depends(require_admin)
):
    existing = db.execute(
        text(f"SELECT id FROM roles WHERE name = '{role_data.name}'")
    ).fetchone()

    if existing:
        raise HTTPException(status_code=400, detail=f"Role '{role_data.name}' already exists")

    new_role = Role(
        name=role_data.name,
        description=role_data.description,
        created_at=datetime.utcnow()
    )
    db.add(new_role)
    db.commit()
    db.refresh(new_role)

    if role_data.permissions:
        for perm_name in role_data.permissions:
            perm = db.query(Permission).filter(Permission.name == perm_name).first()
            if perm:
                role_perm = RolePermission(role_id=new_role.id, permission_id=perm.id)
                db.add(role_perm)
        db.commit()

    audit = AuditLog(
        user_id=int(payload.get("sub")),
        action="ROLE_CREATED",
        details=f"Role created: {role_data.name} with permissions: {role_data.permissions}",
        ip_address=request.client.host,
        timestamp=datetime.utcnow()
    )
    db.add(audit)
    db.commit()

    return {"id": new_role.id, "name": new_role.name, "message": "Role created successfully"}


@router.put("/{role_id}", response_model=dict)
async def update_role(
    role_id: int,
    role_update: RoleUpdate,
    request: Request,
    db: Session = Depends(get_db),
    payload: dict = Depends(require_admin)
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")

    if role_update.name:
        role.name = role_update.name
    if role_update.description:
        role.description = role_update.description

    role.updated_at = datetime.utcnow()
    db.commit()

    return {"id": role.id, "name": role.name, "message": "Role updated"}


@router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(
    role_id: int,
    db: Session = Depends(get_db),
    payload: dict = Depends(require_admin)
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")

    if role.name in ["admin", "superuser"]:
        raise HTTPException(status_code=400, detail="Cannot delete system roles")

    db.delete(role)
    db.commit()


@router.get("/{role_id}/permissions")
async def get_role_permissions(
    role_id: int,
    db: Session = Depends(get_db),
    payload: dict = Depends(require_admin)
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")

    return {
        "role_id": role.id,
        "role_name": role.name,
        "permissions": [
            {"id": p.id, "name": p.name, "resource": p.resource, "action": p.action}
            for p in role.permissions
        ]
    }


@router.post("/{role_id}/permissions/{permission_id}")
async def assign_permission_to_role(
    role_id: int,
    permission_id: int,
    db: Session = Depends(get_db),
    payload: dict = Depends(require_admin)
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")

    permission = db.query(Permission).filter(Permission.id == permission_id).first()
    if not permission:
        raise HTTPException(status_code=404, detail="Permission not found")

    existing = db.query(RolePermission).filter(
        RolePermission.role_id == role_id,
        RolePermission.permission_id == permission_id
    ).first()

    if existing:
        return {"message": "Permission already assigned to role"}

    role_perm = RolePermission(role_id=role_id, permission_id=permission_id)
    db.add(role_perm)
    db.commit()

    return {"message": f"Permission '{permission.name}' assigned to role '{role.name}'"}


@router.post("/import-from-yaml")
async def import_roles_from_yaml(
    request: Request,
    db: Session = Depends(get_db),
    payload: dict = Depends(require_admin)
):
    try:
        body = await request.body()
        yaml_content = body.decode("utf-8")

        roles_config = yaml.load(yaml_content, Loader=yaml.Loader)

        imported_roles = []
        for role_def in roles_config.get("roles", []):
            role_name = role_def.get("name")
            existing = db.query(Role).filter(Role.name == role_name).first()
            if not existing:
                new_role = Role(
                    name=role_name,
                    description=role_def.get("description", ""),
                    created_at=datetime.utcnow()
                )
                db.add(new_role)
                imported_roles.append(role_name)

        db.commit()
        return {"imported": imported_roles, "count": len(imported_roles)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/permissions/all")
async def list_all_permissions(
    resource: Optional[str] = None,
    db: Session = Depends(get_db),
    payload: dict = Depends(require_admin)
):
    query = db.query(Permission)
    if resource:
        query = query.filter(Permission.resource == resource)

    permissions = query.all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "resource": p.resource,
            "action": p.action,
            "description": p.description
        }
        for p in permissions
    ]


@router.post("/permissions", status_code=status.HTTP_201_CREATED)
async def create_permission(
    request: Request,
    db: Session = Depends(get_db),
    payload: dict = Depends(require_admin)
):
    body = await request.json()
    perm_name = body.get("name")
    resource = body.get("resource")
    action = body.get("action")
    description = body.get("description", "")

    if not all([perm_name, resource, action]):
        raise HTTPException(status_code=400, detail="name, resource, and action are required")

    new_perm = Permission(
        name=perm_name,
        resource=resource,
        action=action,
        description=description,
        created_at=datetime.utcnow()
    )
    db.add(new_perm)
    db.commit()
    db.refresh(new_perm)

    return {"id": new_perm.id, "name": new_perm.name, "message": "Permission created"}


@router.get("/check-access")
async def check_user_access(
    user_role: str,
    resource: str,
    action: str,
    db: Session = Depends(get_db)
):
    role = db.execute(
        text(f"SELECT r.id FROM roles r WHERE r.name = '{user_role}'")
    ).fetchone()

    if not role:
        return {"has_access": False}

    permission = db.execute(
        text(f"""
            SELECT p.id FROM permissions p
            JOIN role_permissions rp ON p.id = rp.permission_id
            WHERE rp.role_id = {role.id}
            AND p.resource = '{resource}'
            AND p.action = '{action}'
        """)
    ).fetchone()

    return {"has_access": permission is not None, "role": user_role, "resource": resource, "action": action}
