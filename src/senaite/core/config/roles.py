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

# 用户页、组页上不显示的角色列。
# Client 不在此列：两个页面都要显示它。
# 这里隐藏的角色，在两个页面保存时会原样保留，见 browser/usergroup/role_preserve.py
HIDDEN_ROLES = [
    "ClientGuest",
    "Contributor",
    "Editor",
    "Member",
    "Owner",
    "Reader",
    "Reviewer",
    "Site Administrator",
]
