import asyncio
import json

import httpx
import pytest
from conftest import MN
from fastmcp.exceptions import ToolError

from arcticdata_mcp import eml

PID = "doi:10.18739/TEST"
OBJECT = f"{MN}/object/doi%3A10.18739%2FTEST"
METHODS = "Radar spectra were averaged over 2 s. " * 60


def attribute(n, name, unit="<standardUnit>second</standardUnit>"):
    # Same content in every table, but a different XML id each time, as metadata editors write it.
    return f"""<attribute id="a{n}-{name}"><attributeName>{name}</attributeName>
      <attributeDefinition>{f"{name} definition. " * 40}</attributeDefinition>
      <measurementScale><ratio><unit>{unit}</unit><numericDomain><numberType>real</numberType></numericDomain></ratio></measurementScale>
      <missingValueCode><code>-999</code><codeExplanation>No data</codeExplanation></missingValueCode>
      <annotation><propertyURI label="contains measurements of type">http://ecoinformatics.org/oboe/oboe.1.2/oboe-core.owl#containsMeasurementsOfType</propertyURI>
        <valueURI label="time of measurement">http://purl.dataone.org/odo/ECSO_00002040</valueURI></annotation>
    </attribute>"""


def daily_table(n):
    return f"""<dataTable id="t{n}"><entityName>radar.2022010{n}.nc</entityName><entityDescription>Day {n}</entityDescription>
      <physical><objectName>radar.2022010{n}.nc</objectName><size>100</size>
        <dataFormat><externallyDefinedFormat><formatName>netCDF-4</formatName></externallyDefinedFormat></dataFormat></physical>
      <attributeList id="list{n}">{attribute(n, "time")}{attribute(n, "reflectivity", "<customUnit>dBZ</customUnit>")}</attributeList>
    </dataTable>"""


EML = f"""<?xml version="1.0"?>
<eml:eml xmlns:eml="https://eml.ecoinformatics.org/eml-2.2.0" packageId="{PID}" system="knb">
  <dataset>
    <title>Cloud radar at Summit</title>
    <creator><individualName><givenName>Ada</givenName><surName>Lovelace</surName></individualName>
      <organizationName>CIRES</organizationName><userId directory="https://orcid.org">https://orcid.org/0000-0000-0000-0001</userId></creator>
    <pubDate>2024</pubDate>
    <abstract><para>Radar moments from Summit Station.</para></abstract>
    <keywordSet><keyword>ICECAPS</keyword></keywordSet>
    <coverage>
      <geographicCoverage><geographicDescription>Summit, Greenland</geographicDescription>
        <boundingCoordinates><westBoundingCoordinate>-38.5</westBoundingCoordinate><eastBoundingCoordinate>-38.4</eastBoundingCoordinate>
          <northBoundingCoordinate>72.6</northBoundingCoordinate><southBoundingCoordinate>72.5</southBoundingCoordinate></boundingCoordinates></geographicCoverage>
      <temporalCoverage><rangeOfDates><beginDate><calendarDate>2022-01-01</calendarDate></beginDate>
        <endDate><calendarDate>2022-12-31</calendarDate></endDate></rangeOfDates></temporalCoverage>
    </coverage>
    <annotation><propertyURI label="theme">http://www.w3.org/ns/dcat#theme</propertyURI>
      <valueURI label="Atmospheric Science">https://purl.dataone.org/odo/ADCAD_00039</valueURI></annotation>
    <contact><organizationName>NOAA</organizationName><electronicMailAddress>x@noaa.gov</electronicMailAddress></contact>
    <methods><methodStep><description><para>{METHODS}</para></description></methodStep></methods>
    <project><title>ICECAPS</title>
      <personnel><individualName><surName>Neely</surName></individualName><role>coPrincipalInvestigator</role></personnel>
      <award><funderName>National Science Foundation</funderName><awardNumber>1303879</awardNumber><title>ICECAPS award</title></award>
    </project>
    {daily_table(1)}{daily_table(2)}{daily_table(3)}
    <dataTable id="t9"><entityName>sites.csv</entityName>
      <attributeList><attribute id="s1"><attributeName>site</attributeName><attributeDefinition>Site code</attributeDefinition>
        <measurementScale><nominal><nonNumericDomain><enumeratedDomain>
          <codeDefinition><code>SUM</code><definition>Summit</definition></codeDefinition></enumeratedDomain></nonNumericDomain></nominal></measurementScale>
      </attribute></attributeList></dataTable>
    <dataTable id="t10"><entityName>sites_copy.csv</entityName><attributeList><references>list1</references></attributeList></dataTable>
    <otherEntity><entityName>report.pdf</entityName><entityType>PDF</entityType></otherEntity>
  </dataset>
  <additionalMetadata><metadata><unitList>
    <unit id="dBZ" name="dBZ" unitType="dimensionless"><description>Decibels relative to Z</description></unit>
  </unitList></metadata></additionalMetadata>
</eml:eml>"""

ISO = '<?xml version="1.0"?><gmi:MI_Metadata xmlns:gmi="http://www.isotc211.org/2005/gmi"><title>ISO</title></gmi:MI_Metadata>'


def load(xml):
    return eml.parse(xml)[1]


@pytest.fixture
def doc():
    return load(EML)


def test_identical_schemas_are_deduplicated(doc):
    groups = doc.entity_groups()
    assert len(doc.schemas) == 2
    [daily] = [g for g in groups if g.get("schema_id") == "S1"]
    # Three daily tables plus one that points at the first one's list via <references>.
    assert daily["n_entities"] == 4 and daily["n_attributes"] == 2
    assert daily["attribute_names"] == ["time", "reflectivity"]
    assert daily["example_entities"] == ["radar.20220101.nc", "radar.20220102.nc", "radar.20220103.nc"]
    [other] = [g for g in groups if "schema_id" not in g]
    assert other == {
        "entity_types": {"otherEntity": 1},
        "n_entities": 1,
        "n_attributes": 0,
        "example_entities": ["report.pdf"],
    }


def test_attributes_are_copied_whole(doc):
    time, refl = doc.schemas["S1"]
    assert time["attributeName"] == "time" and "id" not in time
    assert time["measurementScale"] == {
        "ratio": {"unit": {"standardUnit": "second"}, "numericDomain": {"numberType": "real"}}
    }
    assert time["missingValueCode"] == {"code": "-999", "codeExplanation": "No data"}
    assert time["annotation"]["valueURI"] == {
        "label": "time of measurement",
        "#text": "http://purl.dataone.org/odo/ECSO_00002040",
    }
    assert refl["measurementScale"]["ratio"]["unit"]["customUnit"] == {
        "#text": "dBZ",
        "unit_definition": {"name": "dBZ", "unitType": "dimensionless", "description": "Decibels relative to Z"},
    }
    [site] = doc.schemas["S2"]
    assert eml.attribute_codes(site) == [{"code": "SUM", "definition": "Summit"}]


def column(scale):
    return f"<attribute><attributeName>x</attributeName><measurementScale>{scale}</measurementScale></attribute>"


def one_table(*attrs, extra=""):
    tables = "".join(
        f'<dataTable id="t{i}"><entityName>t{i}</entityName><attributeList>{a}</attributeList></dataTable>'
        for i, a in enumerate(attrs)
    )
    return f'<eml:eml xmlns:eml="https://eml.ecoinformatics.org/eml-2.2.0"><dataset><title>T</title>{tables}{extra}</dataset></eml:eml>'


def test_tree_keeps_what_fixed_paths_dropped():
    d = load(
        one_table(
            column("""<dateTime><formatString>YYYY</formatString><dateTimeDomain>
          <bounds><minimum exclusive="false">1990</minimum></bounds><bounds><maximum exclusive="true">2030</maximum></bounds>
          </dateTimeDomain></dateTime>"""),
            column("<nominal><nonNumericDomain><references>codes</references></nonNumericDomain></nominal>"),
            column("""<nominal><nonNumericDomain><enumeratedDomain><entityCodeList><entityReference>t0</entityReference>
          <valueAttributeReference>a</valueAttributeReference><definitionAttributeReference>b</definitionAttributeReference>
          </entityCodeList></enumeratedDomain></nonNumericDomain></nominal>"""),
            extra="""<additionalMetadata><nonNumericDomain id="codes"><enumeratedDomain>
          <codeDefinition><code>A</code><definition>Alpha</definition></codeDefinition>
          <codeDefinition><code>B</code><definition>Beta</definition></codeDefinition></enumeratedDomain></nonNumericDomain></additionalMetadata>""",
        )
    )
    [date], [ref], [ecl] = d.schemas.values()
    assert date["measurementScale"]["dateTime"]["dateTimeDomain"]["bounds"] == [
        {"minimum": {"exclusive": "false", "#text": "1990"}},
        {"maximum": {"exclusive": "true", "#text": "2030"}},
    ]
    assert [c["code"] for c in eml.attribute_codes(ref)] == ["A", "B"]
    assert (
        ecl["measurementScale"]["nominal"]["nonNumericDomain"]["enumeratedDomain"]["entityCodeList"]["entityReference"]
        == "t0"
    )


def test_columns_differing_only_in_a_flag_get_different_schemas():
    bound = '<ratio><unit><standardUnit>meter</standardUnit></unit><numericDomain><numberType>real</numberType><bounds><minimum exclusive="{}">0</minimum></bounds></numericDomain></ratio>'
    d = load(one_table(column(bound.format("true")), column(bound.format("false"))))
    assert len(d.schemas) == 2


def test_unresolved_reference_is_flagged():
    d = load(one_table("<references>nowhere</references>"))
    assert d.entities[0]["unresolved_reference"] == "nowhere" and "schema_id" not in d.entities[0]
    assert d.outline()["unresolved_references"] == ["nowhere"]


def test_temporal_coverage_ignores_empty_and_non_iso_dates():
    cov = """<coverage><temporalCoverage><singleDateTime> </singleDateTime></temporalCoverage>
      <temporalCoverage><singleDateTime><calendarDate>2010</calendarDate></singleDateTime></temporalCoverage>
      <temporalCoverage><rangeOfDates><beginDate><calendarDate>2009-06-01</calendarDate><time>12:00:00</time></beginDate>
        <endDate><calendarDate>2011-01-01</calendarDate></endDate></rangeOfDates></temporalCoverage>
      <temporalCoverage><singleDateTime><alternativeTimeScale><timeScaleName>Ma</timeScaleName><timeScaleAgeEstimate>66</timeScaleAgeEstimate>
        </alternativeTimeScale></singleDateTime></temporalCoverage></coverage>"""
    d = load(one_table(extra=cov))
    assert d.outline()["coverage"]["temporal"] == {
        "begin": "2009-06-01T12:00:00",
        "end": "2011-01-01",
        "other_values": ["Ma 66"],
    }
    empty = load(one_table(extra="<coverage><temporalCoverage><singleDateTime/></temporalCoverage></coverage>"))
    assert "temporal" not in empty.outline().get("coverage", {})


def test_fit_codes_cuts_an_oversized_code_list():
    codes = "".join(
        f"<codeDefinition><code>C{i}</code><definition>Station {i}</definition></codeDefinition>" for i in range(2000)
    )
    [[attr]] = load(
        one_table(
            column(
                f"<nominal><nonNumericDomain><enumeratedDomain>{codes}</enumeratedDomain></nonNumericDomain></nominal>"
            )
        )
    ).schemas.values()
    fitted = eml.fit_codes(attr, 1000)
    assert len(json.dumps(fitted)) <= 1000
    kept = eml.attribute_codes(fitted)
    assert kept and kept == eml.attribute_codes(attr)[: len(kept)]
    assert fitted["codeDefinition_omitted"] == 2000 - len(kept)
    assert eml.fit_codes(attr, 10**7) is attr


def test_outline(doc):
    o = doc.outline()
    assert o["title"] == "Cloud radar at Summit" and o["creators"] == ["Ada Lovelace"]
    assert o["abstract"] == "Radar moments from Summit Station."
    assert o["coverage"]["bounding_box"] == {"west": -38.5, "east": -38.4, "north": 72.6, "south": 72.5}
    assert o["coverage"]["temporal"] == {"begin": "2022-01-01", "end": "2022-12-31"}
    assert o["methods_chars"] == len(METHODS.strip()) and o["methods_preview"].endswith(" ...")
    assert o["annotations"][0]["value"] == "Atmospheric Science"
    assert o["n_entities"] == 6 and o["n_schemas"] == 2
    assert len(json.dumps(o)) < len(EML) / 2


def test_find_schema(doc):
    assert doc.find_schema(None, "sites.csv") == "S2"
    assert doc.find_schema(None, "sites_copy.csv") == "S1"
    with pytest.raises(ToolError, match="pass schema_id"):
        doc.find_schema(None, None)
    with pytest.raises(ToolError, match="no attribute list"):
        doc.find_schema(None, "report.pdf")
    with pytest.raises(ToolError, match="Unknown schema_id"):
        doc.find_schema("S7", None)


def test_sections(doc):
    people = doc.people()
    assert people["creators"][0]["userId"] == {
        "directory": "https://orcid.org",
        "#text": "https://orcid.org/0000-0000-0000-0001",
    }
    assert people["contacts"] == [{"organizationName": "NOAA", "electronicMailAddress": "x@noaa.gov"}]
    [project] = doc.project()
    assert project["award"] == {
        "funderName": "National Science Foundation",
        "awardNumber": "1303879",
        "title": "ICECAPS award",
    }
    assert project["personnel"] == {"individualName": {"surName": "Neely"}, "role": "coPrincipalInvestigator"}
    anns = doc.annotations()
    assert [a["attribute"] for a in anns["attributes"]["S1"]] == ["time", "reflectivity"]
    assert anns["dataset"][0]["property"] == "theme"


def test_antimeridian_boxes_are_not_merged():
    two = EML.replace(
        "</coverage>",
        """<geographicCoverage><geographicDescription>Chukchi</geographicDescription>
      <boundingCoordinates><westBoundingCoordinate>170</westBoundingCoordinate><eastBoundingCoordinate>-170</eastBoundingCoordinate>
      <northBoundingCoordinate>75</northBoundingCoordinate><southBoundingCoordinate>70</southBoundingCoordinate></boundingCoordinates>
      </geographicCoverage></coverage>""",
    )
    cov = load(two).coverage_summary()
    assert cov["n_geographic"] == 2 and "bounding_box" not in cov


def test_missing_sections():
    bare = load(
        '<eml:eml xmlns:eml="https://eml.ecoinformatics.org/eml-2.2.0"><dataset><title>T</title></dataset></eml:eml>'
    )
    assert bare.outline() == {
        "format": "EML",
        "eml_namespace": "https://eml.ecoinformatics.org/eml-2.2.0",
        "title": "T",
        "n_entities": 0,
        "n_schemas": 0,
    }
    assert bare.methods_text() is None and bare.coverage() == {} and bare.project() == []


def test_page_items():
    items = [{"n": i} for i in range(10)]
    page, nxt = eml.page_items(items, 0, 30)
    assert page == items[:3] and nxt == 3
    assert eml.page_items(items, 9, 30) == ([{"n": 9}], None)
    # One item is always returned, even if it is larger than the budget.
    assert eml.page_items([{"x": "y" * 100}], 0, 10)[0] == [{"x": "y" * 100}]
    assert eml.page_items([], 0, 10) == ([], None)
    with pytest.raises(ToolError, match="offset 10 is past the end"):
        eml.page_items(items, 10, 30)


def test_page_text():
    assert eml.page_text("abcdef", 2, 3) == ("cde", 5)
    assert eml.page_text("abcdef", 5, 3) == ("f", None)
    with pytest.raises(ToolError, match=r"offset 50000 is past the end \(6 chars\)"):
        eml.page_text("abcdef", 50_000, 3)


async def test_tool_defaults_to_outline(client, mock_api):
    mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=EML))
    r = (await client.call_tool("get_metadata_document", {"pid": PID})).structured_content
    assert r["section"] == "outline" and r["document_chars"] == len(EML)
    assert r["entity_groups"][0]["schema_id"] == "S1" and "document" not in r


async def test_tool_attributes_paging(client, mock_api):
    mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=EML))
    call = {"pid": PID, "section": "attributes", "entity": "radar.20220102.nc", "max_chars": 1000}
    first = (await client.call_tool("get_metadata_document", call)).structured_content
    assert first["schema_id"] == "S1" and first["n_entities"] == 4 and first["n_attributes"] == 2
    assert [a["attributeName"] for a in first["attributes"]] == ["time"] and first["next_offset"] == 1
    rest = (await client.call_tool("get_metadata_document", {**call, "offset": 1})).structured_content
    assert [a["attributeName"] for a in rest["attributes"]] == ["reflectivity"] and rest["next_offset"] is None


async def test_tool_entities_and_methods(client, mock_api):
    mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=EML))
    ents = (await client.call_tool("get_metadata_document", {"pid": PID, "section": "entities"})).structured_content
    assert ents["n_entities"] == 6 and ents["next_offset"] is None
    assert ents["entities"][0] == {
        "index": 0,
        "type": "dataTable",
        "id": "t1",
        "schema_id": "S1",
        "n_attributes": 2,
        "entityName": "radar.20220101.nc",
        "entityDescription": "Day 1",
        "physical": {
            "objectName": "radar.20220101.nc",
            "size": "100",
            "dataFormat": {"externallyDefinedFormat": {"formatName": "netCDF-4"}},
        },
    }
    first = (
        await client.call_tool("get_metadata_document", {"pid": PID, "section": "methods", "max_chars": 1000})
    ).structured_content
    rest = (
        await client.call_tool("get_metadata_document", {"pid": PID, "section": "methods", "offset": 1000})
    ).structured_content
    assert first["next_offset"] == 1000 and rest["next_offset"] is None
    assert first["text"] + rest["text"] == METHODS.strip()


async def test_tool_raw_paging(client, mock_api):
    mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=EML))
    r = (
        await client.call_tool("get_metadata_document", {"pid": PID, "section": "raw", "offset": 10, "max_chars": 1000})
    ).structured_content
    assert r["document"] == EML[10:1010] and r["next_offset"] == 1010


async def test_tool_non_eml_falls_back_to_raw(client, mock_api):
    mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=ISO))
    r = (await client.call_tool("get_metadata_document", {"pid": PID})).structured_content
    assert r["format"] == "MI_Metadata" and r["document"] == ISO and r["next_offset"] is None
    assert "not EML" in r["warning"] and "section='raw'" in r["warning"] and "entity_groups" not in r
    with pytest.raises(ToolError, match="only available for EML"):
        await client.call_tool("get_metadata_document", {"pid": PID, "section": "coverage"})


async def test_tool_eml_without_dataset_falls_back_to_raw(client, mock_api):
    software = '<eml:eml xmlns:eml="https://eml.ecoinformatics.org/eml-2.2.0"><software><title>Tool</title></software></eml:eml>'
    mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=software))
    r = (await client.call_tool("get_metadata_document", {"pid": PID})).structured_content
    assert r["format"] == "eml/software" and r["document"] == software
    assert "describes software, not a dataset" in r["warning"]
    with pytest.raises(ToolError, match=r"<eml/software>"):
        await client.call_tool("get_metadata_document", {"pid": PID, "section": "people"})


async def test_tool_pages_oversized_codes(client, mock_api):
    codes = "".join(
        f"<codeDefinition><code>C{i}</code><definition>Station {i}</definition></codeDefinition>" for i in range(500)
    )
    xml = one_table(
        column(f"<nominal><nonNumericDomain><enumeratedDomain>{codes}</enumeratedDomain></nonNumericDomain></nominal>")
    )
    mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=xml))
    r = (
        await client.call_tool("get_metadata_document", {"pid": PID, "section": "attributes", "max_chars": 2000})
    ).structured_content
    assert len(json.dumps(r["attributes"])) <= 2000 and r["attributes"][0]["codeDefinition_omitted"] > 0 and "note" in r
    seen, offset = [], 0
    while offset is not None:
        page = (
            await client.call_tool(
                "get_metadata_document",
                {"pid": PID, "section": "codes", "attribute": "x", "offset": offset, "max_chars": 2000},
            )
        ).structured_content
        assert len(json.dumps(page["codes"])) <= 2000
        seen += page["codes"]
        offset = page["next_offset"]
    assert [c["code"] for c in seen] == [f"C{i}" for i in range(500)] and page["n_codes"] == 500


async def test_tool_fetches_each_document_once_while_paging(client, mock_api):
    route = mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=EML))
    for offset in (0, 1000):
        await client.call_tool(
            "get_metadata_document", {"pid": PID, "section": "raw", "offset": offset, "max_chars": 1000}
        )
    await client.call_tool("get_metadata_document", {"pid": PID, "section": "entities"})
    assert route.call_count == 1


def fetcher(log, text):
    async def fetch():
        log.append(text)
        await asyncio.sleep(0)
        return text

    return fetch


async def test_document_cache_is_bounded_by_size():
    cache, fetched = eml.DocumentCache(max_chars=10, ttl=60), []
    for pid in ("aaaa", "bbbb", "aaaa", "cccc", "bbbb"):
        await cache.get(pid, fetcher(fetched, pid))
    assert fetched == ["aaaa", "bbbb", "cccc", "bbbb"]  # "bbbb" was evicted to make room for "cccc"
    assert cache.cached_chars <= 10
    big = "x" * 11
    await cache.get(big, fetcher(fetched, big))
    await cache.get(big, fetcher(fetched, big))
    assert fetched.count(big) == 2 and big not in cache._entries  # larger than the budget: never cached
    cache.ttl = 0
    await cache.get("cccc", fetcher(fetched, "cccc"))
    assert fetched[-1] == "cccc"


async def test_document_cache_shares_one_download_and_one_parse():
    cache, fetched = eml.DocumentCache(), []
    docs = await asyncio.gather(*(cache.get(PID, fetcher(fetched, EML)) for _ in range(3)))
    assert fetched == [EML] and docs[0] is docs[1] is docs[2]
    calls = []
    real_parse = eml.parse

    def counting_parse(text):
        calls.append(1)
        return real_parse(text)

    eml.parse = counting_parse
    try:
        results = await asyncio.gather(*(docs[0].parsed() for _ in range(3)))
    finally:
        eml.parse = real_parse
    assert len(calls) == 1 and results[0] is results[1] is results[2] and results[0][0] == "eml"


async def test_document_cache_failed_fetch_is_not_cached():
    cache, attempts = eml.DocumentCache(), []

    async def failing():
        attempts.append(1)
        raise ToolError("down")

    for _ in range(2):
        with pytest.raises(ToolError, match="down"):
            await cache.get(PID, failing)
    assert len(attempts) == 2


def test_values_beyond_attributes_are_copied_whole():
    d = load("""<eml:eml xmlns:eml="https://eml.ecoinformatics.org/eml-2.2.0"><dataset><title>T</title>
      <creator><individualName><surName>Doe</surName></individualName><phone phonetype="voice">555-0100</phone>
        <userId directory="https://orcid.org">0000-0001</userId></creator>
      <keywordSet><keyword keywordType="place">Utqiagvik</keyword><keywordThesaurus>GCMD</keywordThesaurus></keywordSet>
      <distribution><online><url function="information">https://example.org/project</url></online></distribution>
      <project><title>P</title><personnel><individualName><surName>Roe</surName></individualName><phone>555-0101</phone>
        <role>PI</role></personnel></project>
      <otherEntity id="e1"><entityName>a.zip</entityName>
        <physical><objectName>a_v2.zip</objectName><size unit="bytes">42</size>
          <authentication method="MD5">abc123</authentication>
          <distribution><online><url function="download">https://example.org/a.zip</url></online></distribution></physical>
        <entityType>application/zip</entityType></otherEntity>
      <dataTable><entityName>t</entityName><attributeList><attribute><attributeName>x</attributeName>
        <measurementScale><ratio><unit><customUnit>dBZ</customUnit></unit></ratio></measurementScale></attribute></attributeList></dataTable>
      </dataset><additionalMetadata><metadata><unitList>
        <unit id="dBZ" name="dBZ" abbreviation="dBZ" unitType="dimensionless"/></unitList></metadata></additionalMetadata></eml:eml>""")
    people = d.people()["creators"][0]
    assert people["phone"] == {"phonetype": "voice", "#text": "555-0100"}
    assert people["userId"] == {"directory": "https://orcid.org", "#text": "0000-0001"}
    assert d.project()[0]["personnel"]["phone"] == "555-0101"
    o = d.outline()
    assert o["keyword_sets"] == [
        {"keyword": {"keywordType": "place", "#text": "Utqiagvik"}, "keywordThesaurus": "GCMD"}
    ]
    assert o["distribution"] == [
        {"online": {"url": {"function": "information", "#text": "https://example.org/project"}}}
    ]
    ent = d.entities[0]
    assert ent["entityType"] == "application/zip" and ent["id"] == "e1"
    assert ent["physical"]["size"] == {"unit": "bytes", "#text": "42"}
    assert ent["physical"]["authentication"] == {"method": "MD5", "#text": "abc123"}
    assert ent["physical"]["distribution"]["online"]["url"]["function"] == "download"
    assert d.find_schema(None, "t") == "S1" and eml.entity_file(ent) == "a_v2.zip"
    assert "attributeList" not in d.entities[1]
    [attr] = d.schemas["S1"]
    assert attr["measurementScale"]["ratio"]["unit"]["customUnit"]["unit_definition"]["abbreviation"] == "dBZ"


FIELD_LIST = """<queryEngineDescription><name>solr</name>
  <queryField><name>id</name><returnable>true</returnable></queryField>
  <queryField><name>title</name><returnable>true</returnable></queryField>
  <queryField><name>licenseName</name><returnable>true</returnable></queryField>
  <queryField><name>attributeName</name><returnable>true</returnable></queryField>
  <queryField><name>text</name><returnable>true</returnable></queryField>
  <queryField><name>documents</name><returnable>true</returnable></queryField>
  <queryField><name>_version_</name><returnable>true</returnable></queryField>
  <queryField><name>hidden</name><returnable>false</returnable></queryField>
</queryEngineDescription>"""
FULL_DOC = {
    "id": PID,
    "title": "T",
    "attribute": ["a"],
    "attributeName": ["a"],
    "text": "t",
    "documents": ["d"],
    "_version_": 1,
}


async def test_dataset_details_uses_index_field_list(client, mock_api):
    fields = mock_api.get(f"{MN}/query/solr").mock(return_value=httpx.Response(200, text=FIELD_LIST))
    route = mock_api.get(f"{MN}/query/solr/").mock(
        return_value=httpx.Response(200, json={"response": {"numFound": 1, "docs": [{"id": PID}]}})
    )
    await client.call_tool("get_dataset_details", {"pid": PID})
    await client.call_tool("get_dataset_details", {"pid": PID})
    assert route.calls.last.request.url.params["fl"] == "id,title,licenseName"
    assert fields.call_count == 1  # cached
    await client.call_tool("get_dataset_details", {"pid": PID, "fields": "*"})
    assert route.calls.last.request.url.params["fl"] == "*"


async def test_dataset_details_falls_back_when_field_list_fails(client, mock_api):
    mock_api.get(f"{MN}/query/solr").mock(return_value=httpx.Response(500, text="boom"))
    route = mock_api.get(f"{MN}/query/solr/").mock(
        return_value=httpx.Response(200, json={"response": {"numFound": 1, "docs": [FULL_DOC]}})
    )
    r = (await client.call_tool("get_dataset_details", {"pid": PID})).structured_content
    assert route.calls.last.request.url.params["fl"] == "*"
    assert {k for k in r if k != "landing_url"} == {"id", "title"}


def test_outline_names_and_places():
    d = load(
        one_table(
            extra="<shortName>SR</shortName><series>Radar 3</series><language>english</language><pubPlace>ADC</pubPlace>"
        )
    )
    o = d.outline()
    assert (o["short_name"], o["series"], o["language"], o["pub_place"]) == ("SR", "Radar 3", "english", "ADC")


def test_coverage_keeps_polygons_taxon_ids_and_references():
    cov = """<coverage id="c1"><geographicCoverage><geographicDescription>Lake</geographicDescription>
        <datasetGPolygon><datasetGPolygonOuterGRing><gRing>-150 70, -149 70, -149 71</gRing></datasetGPolygonOuterGRing>
        </datasetGPolygon></geographicCoverage>
      <taxonomicCoverage><taxonomicSystem><identifierName>Ada</identifierName></taxonomicSystem>
        <generalTaxonomicCoverage>Mosses</generalTaxonomicCoverage>
        <taxonomicClassification><taxonRankName>Genus</taxonRankName><taxonRankValue>Sphagnum</taxonRankValue>
          <taxonId provider="https://www.itis.gov">14365</taxonId></taxonomicClassification></taxonomicCoverage>
      </coverage>"""
    # A second coverage that only points at the first is read as the first.
    d = load(one_table(extra=cov + "<coverage><references>c1</references></coverage>"))
    c = d.coverage()
    assert len(c["geographic"]) == 2 and c["geographic"][0]["polygons"] == [
        {"datasetGPolygonOuterGRing": {"gRing": "-150 70, -149 70, -149 71"}}
    ]
    assert c["taxonomic"][0]["taxon_ids"] == [{"provider": "https://www.itis.gov", "#text": "14365"}]
    assert c["taxonomic_summary"] == ["Mosses", "Mosses"]
    assert c["taxonomic_systems"][0] == {"identifierName": "Ada"}
    assert not d.unresolved


def test_literature_keeps_citation_ids_for_markdown_keys():
    d = load(
        one_table(
            extra="<abstract><markdown>As in [@paper1; @ref2; @use3].</markdown></abstract>"
            '<referencePublication id="ref2"><title>Data paper</title></referencePublication>'
            '<usageCitation id="use3"><title>Used here</title></usageCitation>'
            '<literatureCited><citation id="paper1"><title>Old paper</title></citation>'
            "<citation><references>ref2</references></citation></literatureCited>"
        )
    )
    lit = {item["type"]: item["citation"] for item in d.literature()}
    assert lit["reference_publications"] == {"id": "ref2", "title": "Data paper"}
    assert lit["usage_citations"] == {"id": "use3", "title": "Used here"}
    # A citation that references another is returned as that one, with its key.
    assert lit["literature_cited"]["citation"] == [
        {"id": "paper1", "title": "Old paper"},
        {"id": "ref2", "title": "Data paper"},
    ]


def polygon(n_points, base=0):
    points = "".join(
        f"<gRingPoint><gRingLatitude>{70 + i / 1000}</gRingLatitude><gRingLongitude>{-150 + base}</gRingLongitude>"
        "</gRingPoint>"
        for i in range(n_points)
    )
    return f"<datasetGPolygon><datasetGPolygonOuterGRing>{points}</datasetGPolygonOuterGRing></datasetGPolygon>"


def test_fit_polygons_cuts_oversized_polygons():
    geo = f"<coverage><geographicCoverage><geographicDescription>Big</geographicDescription>{polygon(5)}{polygon(2000)}{polygon(5)}</geographicCoverage></coverage>"
    [place] = load(one_table(extra=geo)).coverage()["geographic"]
    fitted = eml.fit_polygons(place, 2000)
    assert len(json.dumps(fitted)) <= 2000
    assert fitted["polygons"] == place["polygons"][:1] and fitted["polygons_omitted"] == 2
    assert fitted["description"] == "Big" and "polygons_omitted" not in place
    assert eml.fit_polygons(place, 10**7) is place


async def test_tool_pages_coverage(client, mock_api):
    places = "".join(
        f"<geographicCoverage><geographicDescription>Site {i}</geographicDescription>{polygon(20, i)}</geographicCoverage>"
        for i in range(30)
    )
    huge = (
        f"<geographicCoverage><geographicDescription>Huge</geographicDescription>{polygon(3000)}</geographicCoverage>"
    )
    temporal = (
        "<temporalCoverage><singleDateTime><calendarDate>2020-01-01</calendarDate></singleDateTime></temporalCoverage>"
    )
    xml = one_table(extra=f"<coverage>{places}{huge}{temporal}</coverage>")
    mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=xml))
    seen, offset, pages = [], 0, []
    while offset is not None:
        r = (
            await client.call_tool(
                "get_metadata_document", {"pid": PID, "section": "coverage", "offset": offset, "max_chars": 5000}
            )
        ).structured_content
        assert r["n_geographic"] == 31 and r["temporal"] == [{"date": "2020-01-01"}]
        assert len(json.dumps(r["geographic"])) <= 5000
        seen += r["geographic"]
        pages.append(r)
        offset = r["next_offset"]
    assert len(pages) > 1
    assert [g["description"] for g in seen] == [f"Site {i}" for i in range(30)] + ["Huge"]
    assert seen[-1]["polygons_omitted"] == 1 and seen[-1]["polygons"] == []
    assert "section='raw'" in pages[-1]["note"] and "note" not in pages[0]


def test_literature_and_maintenance():
    extra = """<maintenance><description><para>Updated yearly.</para></description>
        <maintenanceUpdateFrequency>annually</maintenanceUpdateFrequency></maintenance>
      <referencePublication><title>Paper about it</title><bibtex>@article{x}</bibtex></referencePublication>
      <usageCitation><title>Paper using it</title></usageCitation>
      <literatureCited><citation><title>Older paper</title></citation><bibtex>@book{y}</bibtex></literatureCited>"""
    d = load(one_table(extra=extra))
    assert d.maintenance() == {
        "maintenance": {"description": "Updated yearly.", "maintenanceUpdateFrequency": "annually"}
    }
    assert d.literature() == [
        {"type": "reference_publications", "citation": {"title": "Paper about it", "bibtex": "@article{x}"}},
        {"type": "usage_citations", "citation": {"title": "Paper using it"}},
        {"type": "literature_cited", "citation": {"citation": {"title": "Older paper"}, "bibtex": "@book{y}"}},
    ]
    bare = load(one_table())
    assert bare.literature() == [] and bare.maintenance() is None


def test_citations_mixed_into_literature_and_maintenance_text_are_kept():
    """A citation inside prose becomes a placeholder in the text, with the citation itself returned beside it."""
    extra = """<maintenance><description><para>Some <citation><title>Method paper</title></citation> text</para>
        </description></maintenance>
      <literatureCited>See <citation><title>X</title></citation> too</literatureCited>"""
    d = load(one_table(extra=extra))
    (item,) = d.literature()
    assert item["type"] == "literature_cited" and "[citation 1]" in str(item["citation"])
    assert item["elements"]["citations"][0]["title"] == "X"
    maintenance = d.maintenance()
    assert "[citation 1]" in str(maintenance["maintenance"])
    assert maintenance["elements"]["citations"][0]["title"] == "Method paper"


async def test_tool_new_sections(client, mock_api):
    xml = one_table(extra="<introduction><para>Start here.</para></introduction>")
    mock_api.get(OBJECT).mock(return_value=httpx.Response(200, text=xml))
    intro = (
        await client.call_tool("get_metadata_document", {"pid": PID, "section": "introduction"})
    ).structured_content
    assert intro["text"] == "Start here."
    lit = (await client.call_tool("get_metadata_document", {"pid": PID, "section": "literature"})).structured_content
    assert "literature_cited" not in lit
    with pytest.raises(ToolError, match="no maintenance section"):
        await client.call_tool("get_metadata_document", {"pid": PID, "section": "maintenance"})
