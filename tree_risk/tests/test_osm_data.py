import osm_data


def test_tag_reads_hstore_values():
    tags = '"service"=>"yard","usage"=>"main","name"=>"say \\"hi\\""'
    assert osm_data._tag(tags, "service") == "yard"
    assert osm_data._tag(tags, "usage") == "main"
    assert osm_data._tag(tags, "name") == 'say \\"hi\\"'
    assert osm_data._tag(tags, "electrified") is None
    assert osm_data._tag(None, "service") is None


def test_tag_does_not_match_a_longer_key():
    assert osm_data._tag('"construction:railway"=>"rail"', "railway") is None
