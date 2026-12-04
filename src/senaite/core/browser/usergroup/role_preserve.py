# -*- coding: utf-8 -*-
#
# This file is part of SENAITE.CORE.
#
# SENAITE.CORE is free software: you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation, version 2.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more
# details.
#
# You should have received a copy of the GNU General Public License along with
# this program; if not, write to the Free Software Foundation, Inc., 51
# Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.
#
# Copyright 2018-2025 by it's authors.
# Some rights reserved, see README and LICENSE.

"""用户页、组页保存时保留「页面上看不见的角色」

Plone 原生的保存逻辑用表单提交的角色**整体覆盖**用户/组的直接角色。
而 SENAITE 在这两个页面隐藏了一部分角色列（HIDDEN_ROLES），于是每点一次
保存，这些看不见的角色就被清空。

这里的规则是：**页面上能改什么，才写什么**。
- 可见列：按表单勾选结果写入；
- 不可见列：保持该用户/组原来的直接分配，既不清掉，也不新增；
- 用户页上从组继承来的角色：页面只显示一个图标、没有勾选框（模板里是
  一个隐藏字段），原生保存会把它写成用户的直接分配。这里保持原样，
  不让「保存一次」把组继承的角色固化到用户身上。
"""

from bika.lims import api


def get_direct_roles(principal_id):
    """返回直接分配给该用户/组的角色（不含从组继承来的角色）

    portal_role_manager.getRolesForPrincipal() 会把所在组的角色一并算进来，
    拿它做合并会把继承来的角色固化成直接分配。这里直接读 role manager
    自己的存储，PlonePAS 的 GroupAwareRoleManager 也是这样读的。
    """
    acl_users = api.get_tool("acl_users")
    prm = getattr(acl_users, "portal_role_manager", None)
    store = getattr(prm, "_principal_roles", None)
    if store is None:
        return []
    return list(store.get(principal_id, ()))


def get_inherited_roles(user_id):
    """返回用户从所在组继承来的角色（各组的直接角色之并）"""
    acl_users = api.get_tool("acl_users")
    prm = getattr(acl_users, "portal_role_manager", None)
    store = getattr(prm, "_principal_roles", None)
    user = acl_users.getUserById(user_id)
    if store is None or user is None:
        return []
    roles = []
    for group_id in (user.getGroups() or []):
        for role in store.get(group_id, ()):
            if role not in roles:
                roles.append(role)
    return roles


def merge_roles(submitted, direct, visible, inherited=None):
    """计算保存后应有的直接角色

    :param submitted: 表单提交的角色（可能含空串）
    :param direct: 保存前该用户/组的直接角色
    :param visible: 页面上显示的角色列
    :param inherited: 用户从组继承来的角色（组页面不传）
    :returns: 角色列表：可见列取表单值，不可见列与继承列取原值
    """
    visible = set(visible or [])
    direct = list(direct or [])
    inherited = set(inherited or [])
    result = []
    for role in (submitted or []):
        # 表单里只认可见列；伪造提交的不可见角色一律忽略
        if not role or role not in visible or role in result:
            continue
        # 继承来的角色页面上勾不了，提交上来的是隐藏字段：
        # 原来没有直接分配的，不新增。
        # Manager 例外，沿用原生行为：原生保存会拿「含继承」的角色比对
        # Manager 有没有变，非 Zope 管理员一变就 Forbidden。
        if role in inherited and role not in direct and role != "Manager":
            continue
        result.append(role)
    for role in direct:
        if role in result:
            continue
        # 不可见列保持原值；继承列页面上没有勾选框，也保持原值
        if role not in visible or role in inherited:
            result.append(role)
    return result
