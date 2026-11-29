from app.core import temporal


def test_statute_sets_split_by_vintage():
    post = temporal.statute_set("post_bns")
    assert "Nyaya" in post["penal"]
    pre = temporal.statute_set("pre_bns")
    assert "1860" in pre["penal"] and "1973" in pre["procedure"]


def test_prompt_line_blocks_mixing():
    line = temporal.statute_prompt_line("pre_bns")
    assert "Indian Penal Code" in line and "Never mix" in line
