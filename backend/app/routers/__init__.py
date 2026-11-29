"""业务路由汇总：救护专属路由须先于通用资源路由注册，避免被动态路径抢先匹配。"""
from __future__ import annotations

from app.routers import rescue, resource

ROUTERS = [rescue, resource]
