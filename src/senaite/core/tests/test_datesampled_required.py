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
from bika.lims.adapters import widgetvisibility
from bika.lims.browser.analysisrequest.add2 import ajaxAnalysisRequestAddView
from bika.lims.interfaces import IReceived
from senaite.core.browser.viewlets.sampleheader import SampleHeaderViewlet
from senaite.core.tests.base import BaseTestCase
from zope.interface import alsoProvides
from zope.interface import noLongerProvides

FIELD = "DateSampled"
ERROR_KEY = "DateSampled-0"


class TestDateSampledRequired(BaseTestCase):
    """The "DateSampled" field is required only under some conditions: for
    received samples and if the setup says so. Fields are shared by all
    samples and by all the threads of the process, so the outcome must be
    computed for the sample at hand and must never be stored in the field
    """

    def setUp(self):
        super(TestDateSampledRequired, self).setUp()
        self.setRoles(["Manager"])
        self.samples = self.portal.samples
        self.senaite_setup = api.get_senaite_setup()
        self.bika_setup = api.get_setup()

        # keep the settings to restore them afterwards
        self.setting = self.senaite_setup.getDateSampledRequired()
        self.sampling = self.bika_setup.getSamplingWorkflowEnabled()

        self.sample = self.new_sample("sample-not-received")
        self.received = self.new_sample("sample-received")
        alsoProvides(self.received, IReceived)

        # the field is shared, keep its initial state to check it never changes
        self.field = self.sample.getField(FIELD)
        self.initial = self.field.required

    def tearDown(self):
        noLongerProvides(self.received, IReceived)
        self.senaite_setup.setDateSampledRequired(self.setting)
        self.bika_setup.setSamplingWorkflowEnabled(self.sampling)
        super(TestDateSampledRequired, self).tearDown()

    def new_sample(self, name):
        """Creates a temporary sample, like the one of the add form
        """
        path = "portal_factory/AnalysisRequest/{}".format(name)
        return self.samples.restrictedTraverse(path)

    def configure(self, required=False, sampling=False):
        self.senaite_setup.setDateSampledRequired(required)
        self.bika_setup.setSamplingWorkflowEnabled(sampling)

    def get_add_view(self):
        view = ajaxAnalysisRequestAddView(self.samples, self.request)
        # the add form uses the temporary sample for the schema fields
        view.tmp_ar = self.sample
        return view

    def submit(self):
        """Submits a column with a sample type only, no date sampled
        """
        self.request.form.clear()
        self.request.form.update({"ar_count": 1, "SampleType-0": "dummy"})
        return self.get_add_view().ajax_submit()

    def get_field_errors(self, result):
        return result.get("errors", {}).get("fielderrors", {})

    def test_initial_state(self):
        # a sane starting point for the rest of the tests
        self.assertFalse(self.initial)
        self.assertIs(self.field, self.received.getField(FIELD))

    def test_required_depends_on_the_sample_and_the_setup(self):
        for required in (False, True):
            for sampling in (False, True):
                self.configure(required=required, sampling=sampling)
                # received: always required, whatever the setup says
                self.assertTrue(widgetvisibility.is_date_sampled_required(
                    self.received))
                # not received: set by the sampling workflow or by the setup
                expected = required and not sampling
                self.assertEqual(widgetvisibility.is_date_sampled_required(
                    self.sample), expected)

    def test_is_field_required(self):
        self.configure(required=True)
        self.assertTrue(
            widgetvisibility.is_field_required(self.sample, self.field))
        self.configure(required=False)
        self.assertFalse(
            widgetvisibility.is_field_required(self.sample, self.field))
        self.assertTrue(
            widgetvisibility.is_field_required(self.received, self.field))

        # other fields are required if the field says so
        contact = self.sample.getField("Contact")
        remarks = self.sample.getField("Remarks")
        self.assertTrue(contact.required)
        self.assertTrue(
            widgetvisibility.is_field_required(self.sample, contact))
        self.assertFalse(remarks.required)
        self.assertFalse(
            widgetvisibility.is_field_required(self.sample, remarks))

        # a context other than a sample does not change anything
        self.assertFalse(
            widgetvisibility.is_field_required(self.portal, self.field))

    def test_visibility_does_not_modify_the_field(self):
        widget = self.field.widget
        for required in (False, True):
            for sampling in (False, True):
                self.configure(required=required, sampling=sampling)
                for sample in (self.sample, self.received):
                    for mode in ("add", "edit", "view"):
                        widget.isVisible(sample, mode=mode, field=self.field)
                        self.assertEqual(self.field.required, self.initial)

    def test_visibility_with_sampling_workflow(self):
        # the date is not asked in the add form if the sampling workflow is on
        self.configure(sampling=True)
        widget = self.field.widget
        self.assertEqual(
            widget.isVisible(self.sample, mode="add", field=self.field),
            "invisible")
        self.assertNotEqual(
            widget.isVisible(self.received, mode="add", field=self.field),
            "invisible")
        self.configure(sampling=False)
        self.assertNotEqual(
            widget.isVisible(self.sample, mode="add", field=self.field),
            "invisible")

    def test_add_form_after_viewing_received_sample(self):
        # not required in the setup: the date must not be asked
        self.configure(required=False)

        # open the add form
        view = self.get_add_view()
        self.assertFalse(view.is_field_required(self.field))

        # another user opens a received sample, which used to turn the shared
        # field required
        widget = self.field.widget
        widget.isVisible(self.received, mode="view", field=self.field)
        widget.isVisible(self.received, mode="edit", field=self.field)

        # the add form is not affected
        self.assertFalse(view.is_field_required(self.field))
        errors = self.get_field_errors(self.submit())
        self.assertNotIn(ERROR_KEY, errors)

    def test_add_form_requires_the_date_if_set_in_the_setup(self):
        self.configure(required=True)
        view = self.get_add_view()
        self.assertTrue(view.is_field_required(self.field))

        # opening samples and the add form in any order has no effect
        widget = self.field.widget
        widget.isVisible(self.sample, mode="add", field=self.field)
        widget.isVisible(self.received, mode="view", field=self.field)
        widget.isVisible(self.sample, mode="add", field=self.field)

        self.assertTrue(view.is_field_required(self.field))
        errors = self.get_field_errors(self.submit())
        self.assertIn(ERROR_KEY, errors)

    def test_manage_view_does_not_hide_required_field(self):
        self.configure(required=True)
        view = api.get_view("ar_add_manage", context=self.sample)
        view.tmp_ar = self.sample
        self.assertTrue(view.is_field_required(self.field))
        # required fields are always visible, whatever the configuration says
        view.set_field_visibility({FIELD: False})
        try:
            self.assertTrue(view.is_field_visible(self.field))
            self.configure(required=False)
            self.assertFalse(view.is_field_visible(self.field))
        finally:
            view.flush()

    def get_header(self, sample):
        return SampleHeaderViewlet(sample, self.request, None)

    def test_sample_header(self):
        header = self.get_header(self.received)
        self.assertTrue(header.is_field_required(self.field))
        self.assertTrue(header.is_field_required(self.field, mode="edit"))
        self.assertFalse(header.is_field_required(self.field, mode="view"))

        self.configure(required=False)
        header = self.get_header(self.sample)
        self.assertFalse(header.is_field_required(self.field))
        self.configure(required=True)
        self.assertTrue(header.is_field_required(self.field))

        # the shared field was not touched
        self.assertEqual(self.field.required, self.initial)

    def test_sample_header_validates_required_date(self):
        # a received sample cannot lose its date sampled
        self.request.form.clear()
        self.request.form[FIELD] = ""
        header = self.get_header(self.received)
        errors = header.handle_form_submit(request=self.request)
        self.assertIn(FIELD, errors)
        self.assertEqual(self.field.required, self.initial)


def test_suite():
    from unittest import TestSuite, makeSuite
    suite = TestSuite()
    suite.addTest(makeSuite(TestDateSampledRequired))
    return suite
