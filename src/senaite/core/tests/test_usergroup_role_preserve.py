# -*- coding: utf-8 -*-

import os
import sys
import types
import unittest


def _load_module(name, path):
    """加载模块：py3 用 importlib，py2.7 回退 imp"""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    except (ImportError, AttributeError):
        import imp
        return imp.load_source(name, path)


def _path(*parts):
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", *parts))


class _Namespace(object):
    """py2/py3 兼容的简单命名空间"""

    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class DummyUser(object):

    def __init__(self, groups):
        self._groups = groups

    def getGroups(self):
        return list(self._groups)


class DummyAclUsers(object):
    """模拟 acl_users：portal_role_manager 的直接分配存储 + 用户所在组"""

    def __init__(self, principal_roles, user_groups):
        self.portal_role_manager = _Namespace(
            _principal_roles=dict(principal_roles))
        self._user_groups = user_groups

    def getUserById(self, user_id):
        if user_id not in self._user_groups:
            return None
        return DummyUser(self._user_groups[user_id])


# 原来的 9 个隐藏角色去掉 Client
EXPECTED_HIDDEN = [
    "ClientGuest", "Contributor", "Editor", "Member", "Owner",
    "Reader", "Reviewer", "Site Administrator",
]


class TestHiddenRoles(unittest.TestCase):
    """用户页、组页的隐藏角色列"""

    def test_client_is_visible_other_hidden_roles_unchanged(self):
        module = _load_module("roles_under_test", _path("config", "roles.py"))
        self.assertNotIn("Client", module.HIDDEN_ROLES)
        self.assertEqual(list(module.HIDDEN_ROLES), EXPECTED_HIDDEN)


class TestRolePreserve(unittest.TestCase):
    """保存时：可见列按勾选写，不可见列与继承列保持原值"""

    VISIBLE = ["Analyst", "Client", "LabClerk", "LabManager", "Manager"]

    def setUp(self):
        self._added_modules = {}
        self.acl = DummyAclUsers(
            principal_roles={
                "Clients": ("Client",),
                "Reviewers": ("Reviewer",),
                "Administrators": ("Manager",),
                "grpx": ("Client", "Reviewer", "LabClerk"),
                "u1": ("Client", "Site Administrator", "Analyst"),
                "cuib": (),
            },
            user_groups={
                "u1": ["AuthenticatedUsers"],
                "cuib": ["Clients", "AuthenticatedUsers"],
                "admin2": ["Administrators"],
            })
        self.module = self._load_module_under_test()

    def tearDown(self):
        for name, original in self._added_modules.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original

    def _install_module(self, name, module):
        self._added_modules[name] = sys.modules.get(name)
        sys.modules[name] = module

    def _load_module_under_test(self):
        fake_bika = types.ModuleType("bika")
        fake_lims = types.ModuleType("bika.lims")
        fake_lims.api = _Namespace(
            get_tool=lambda name: self.acl if name == "acl_users" else None)
        fake_bika.lims = fake_lims
        self._install_module("bika", fake_bika)
        self._install_module("bika.lims", fake_lims)
        name = "role_preserve_under_test"
        self._added_modules[name] = sys.modules.get(name)
        return _load_module(
            name, _path("browser", "usergroup", "role_preserve.py"))

    def _save_group(self, group_id, submitted):
        m = self.module
        return sorted(m.merge_roles(
            submitted, m.get_direct_roles(group_id), self.VISIBLE))

    def _save_user(self, user_id, submitted):
        m = self.module
        return sorted(m.merge_roles(
            submitted, m.get_direct_roles(user_id), self.VISIBLE,
            m.get_inherited_roles(user_id)))

    # 组页面

    def test_group_hidden_role_kept_visible_role_follows_form(self):
        """组 X 持有 Client/Reviewer/LabClerk，表单只勾 LabClerk"""
        self.assertEqual(
            self._save_group("grpx", ["", "LabClerk"]),
            ["LabClerk", "Reviewer"])

    def test_group_save_unchanged_keeps_everything(self):
        """组页面原样保存：角色与保存前逐项相同"""
        self.assertEqual(
            self._save_group("grpx", ["", "Client", "LabClerk"]),
            ["Client", "LabClerk", "Reviewer"])
        self.assertEqual(self._save_group("Reviewers", [""]), ["Reviewer"])
        self.assertEqual(self._save_group("Clients", ["", "Client"]), ["Client"])

    def test_group_client_can_be_unticked_and_ticked(self):
        self.assertEqual(self._save_group("Clients", [""]), [])
        self.assertEqual(
            self._save_group("Reviewers", ["", "Client"]),
            ["Client", "Reviewer"])

    def test_forged_hidden_role_is_ignored(self):
        """表单伪造提交不可见角色：不新增"""
        self.assertEqual(
            self._save_group("Clients", ["Client", "Site Administrator"]),
            ["Client"])

    # 用户页面

    def test_user_hidden_role_kept_visible_role_follows_form(self):
        """用户 U 持有 Client/Site Administrator/Analyst，表单只勾 Analyst"""
        self.assertEqual(
            self._save_user("u1", ["Analyst"]),
            ["Analyst", "Site Administrator"])

    def test_user_save_unchanged_keeps_everything(self):
        self.assertEqual(
            self._save_user("u1", ["Analyst", "Client"]),
            ["Analyst", "Client", "Site Administrator"])

    def test_user_inherited_client_not_fixed_as_direct(self):
        """cuib 的 Client 来自 Clients 组；模板对继承列提交隐藏字段，
        保存后直接分配里不能多出 Client"""
        self.assertEqual(self._save_user("cuib", ["Client"]), [])
        self.assertEqual(self._save_user("cuib", []), [])

    def test_user_inherited_manager_follows_native(self):
        """继承来的 Manager 沿用原生行为（否则原生比对会 Forbidden）"""
        self.assertEqual(self._save_user("admin2", ["Manager"]), ["Manager"])

    def test_direct_roles_exclude_group_roles(self):
        self.assertEqual(self.module.get_direct_roles("cuib"), [])
        self.assertEqual(self.module.get_inherited_roles("cuib"), ["Client"])
        self.assertEqual(self.module.get_direct_roles("nobody"), [])
        self.assertEqual(self.module.get_inherited_roles("nobody"), [])


def test_suite():
    suite = unittest.TestSuite()
    loader = unittest.defaultTestLoader
    suite.addTests(loader.loadTestsFromTestCase(TestHiddenRoles))
    suite.addTests(loader.loadTestsFromTestCase(TestRolePreserve))
    return suite
