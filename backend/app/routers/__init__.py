"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import behavior_analysis, cross_module, resource

# 具体前缀路由必须先于 resource 的 /api/{module} 动态路由注册，
# 否则 /api/behavior-analysis/... 会被 {entry_id} 抢先匹配。
ROUTERS = [behavior_analysis, cross_module, resource]
