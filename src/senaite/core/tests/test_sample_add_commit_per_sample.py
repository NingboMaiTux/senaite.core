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

from bika.lims import api
from plone.registry import Record
from plone.registry.interfaces import IRegistry
from senaite.core.registry import get_registry_record
from senaite.core.tests.base import BaseTestCase
from senaite.core.upgrade.v02_07_000 import \
    enable_sample_add_form_commit_per_sample
from zope.component import getUtility

RECORD = ("senaite.core.registry.schema.ISampleRegistry."
          "sample_add_form_commit_per_sample")


class TestSampleAddCommitPerSample(BaseTestCase):
    """The sample add form commits each sample on its own by default, and
    the 2748 upgrade step switches existing sites over
    """

    def get_record(self):
        return getUtility(IRegistry).records.get(RECORD)

    def run_upgrade(self):
        enable_sample_add_form_commit_per_sample(api.get_tool("portal_setup"))

    def test_default_on_new_site(self):
        self.assertTrue(get_registry_record(
            "sample_add_form_commit_per_sample"))

    def test_upgrade_switches_existing_site_on(self):
        # an existing site keeps the old default
        self.get_record().value = False
        self.assertFalse(get_registry_record(
            "sample_add_form_commit_per_sample"))

        self.run_upgrade()
        self.assertTrue(get_registry_record(
            "sample_add_form_commit_per_sample"))

        # running it again changes nothing
        self.run_upgrade()
        self.assertTrue(self.get_record().value)

    def test_upgrade_without_record(self):
        # a site without the record is left alone instead of failing
        records = getUtility(IRegistry).records
        # every records[...] lookup returns a new Record bound to the
        # registry, which would no longer find its field once deleted: keep
        # the field and the value and add a fresh record back afterwards
        field = records[RECORD].field
        value = records[RECORD].value
        del records[RECORD]
        try:
            self.run_upgrade()
            self.assertNotIn(RECORD, records)
        finally:
            records[RECORD] = Record(field, value)
        self.assertTrue(get_registry_record(
            "sample_add_form_commit_per_sample"))


def test_suite():
    from unittest import TestSuite, makeSuite
    suite = TestSuite()
    suite.addTest(makeSuite(TestSampleAddCommitPerSample))
    return suite
