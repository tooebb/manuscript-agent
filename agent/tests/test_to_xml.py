from __future__ import annotations

import copy

from lxml import etree

from manuscript_agent.to_xml import JATS_NS, split_name, to_xml

NS = {"j": JATS_NS}


def test_xml_is_well_formed_and_contains_core_fields(truth_01):
    data = copy.deepcopy(truth_01)

    xml = to_xml(data)
    root = etree.fromstring(xml)

    assert root.tag == f"{{{JATS_NS}}}article"
    assert root.findtext(".//j:article-title", namespaces=NS) == data["front"]["title"]
    assert len(root.findall(".//j:contrib", namespaces=NS)) == 2
    assert len(root.findall(".//j:ref", namespaces=NS)) == len(data["references"])
    assert len(root.findall(".//j:aff", namespaces=NS)) == 2


def test_control_characters_do_not_break_serialization(truth_01):
    data = copy.deepcopy(truth_01)
    data["front"]["title"] = "标题\x00含控制字符"

    xml = to_xml(data)
    root = etree.fromstring(xml)

    assert "\x00" not in root.findtext(".//j:article-title", namespaces=NS)


def test_split_name_handles_chinese_and_western_names():
    assert split_name("张三") == ("张", "三")
    assert split_name("欧阳锋") == ("欧阳", "锋")
    assert split_name("John Smith") == ("Smith", "John")
