"""Boilerplate detection, tested on real passages taken from the student's corpus preview."""
import pytest

from backend.rag.boilerplate import boilerplate_reason

LEGAL = ("DISCLAIMER This report was prepared as an account of work sponsored by an agency of the United States "
         "Government. Neither the United States Government nor any agency thereof, nor Battelle Memorial Institute, "
         "makes any warranty, express or implied, or assumes any legal liability or responsibility.")
LEGAL_NTIS = ("thereof. PACIFIC NORTHWEST NATIONAL LABORATORY operated by BATTELLE Printed in the United States of "
              "America Available to DOE and DOE contractors from the Office of Scientific and Technical Information")
COVER = ("PNNL-23892 Release 3.0 Metering Best Practices A Guide to Achieving Utility Resource Efficiency March 2015 "
         "Prepared for the Federal Energy Management Program U.S. Department of Energy under Contract "
         "DE-AC05-76RL01830 Pacific Northwest National Laboratory Richland, Washington 99352")
COVER_LBNL = ("Building Technologies & Urban Systems Division This work was supported by the Assistant Secretary for "
              "Energy Efficiency, of the U.S. Department of Energy under Contract No. DE-AC02-05CH11231. A review of "
              "data-driven fault detection and diagnostics for building HVAC systems")
CONTACTS = ("iii Contacts Jefferey B. Murrell, P.E. U.S. Department of Energy Metering Program Manager "
            "Phone: (202) 586-3874 E-mail: jefferey.murrell@ee.doe.gov Jay Wrobel Team Leader "
            "Phone: (202) 586-4927 E-mail: jay.wrobel@ee.doe.gov")
ACKNOWLEDGMENTS = "iv Acknowledgments This document summarizes and contributes to a considerable body of work at the Federal Energy Management Program."
AUTHORS = "iii Authors The primary authors of this document are: Kurmit Rockwell, U.S. Department of Energy (DOE)."
TABLE_OF_CONTENTS = "Table of Contents 1. Introduction ........ 1 2. Metering ........ 5 3. Data quality ........ 12 4. Reports ........ 20 5. Appendix ........ 31"

CONTENT = [
    "Air-Handler Data Analysis Key conditions to look for while analyzing the charts: Is there any unoccupied "
    "operation or 24/7 operation Is there a set back during unoccupied period Economizer is not utilized properly",
    "Enable unoccupied mode and night set back control Shut off units at night and weekend. Turn off heating systems "
    "(for reheat only) during summer.",
    "Department of Energy | October 2022 Federal Metering Guidance |Page iii Executive Summary The Federal Energy "
    "Management Program (FEMP) recently updated the Federal Metering Guidance at the direction of the Energy Act.",
    "A frozen meter reading repeats the same value for many hours. Check the communication logs and compare the "
    "meter with the supervision system before concluding that consumption stopped.",
]


@pytest.mark.parametrize("text,reason", [
    (LEGAL, "legal notice"), (LEGAL_NTIS, "legal notice"), (COVER, "cover page"), (COVER_LBNL, "cover page"),
    (CONTACTS, "contacts"), (ACKNOWLEDGMENTS, "front matter"), (AUTHORS, "front matter"),
    (TABLE_OF_CONTENTS, "table of contents"),
])
def test_boilerplate_is_recognised_with_its_reason(text, reason):
    assert boilerplate_reason(text) == reason


@pytest.mark.parametrize("text", CONTENT)
def test_real_content_is_kept(text):
    assert boilerplate_reason(text) is None


def test_a_long_passage_that_mentions_a_contract_is_content():
    text = ("Metering is required under contract with the utility. " + "The meter data should be validated daily. " * 60)

    assert boilerplate_reason(text) is None


def test_prepared_for_alone_is_not_a_cover_page():
    assert boilerplate_reason("This checklist was prepared for operators to review the schedule of the air handlers.") is None


def test_a_single_email_is_not_a_contact_list():
    assert boilerplate_reason("Send questions about the meter data to the energy manager at energy@example.org today.") is None


def test_words_starting_with_a_roman_letter_are_handled():
    assert boilerplate_reason("Contacts: see the energy manager of each site for details about the meters.") == "front matter"
    assert boilerplate_reason("Civil engineers should check the meter installation before the first reading.") is None
