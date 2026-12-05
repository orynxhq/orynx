"""Tests for the chain choice in the kit builder (Robinhood Chain default, Elysium on Ascend or Montra).

The helpers are pulled straight out of the source with ast, so these tests need no API keys.
Run from the repo root:  python -m pytest tests -q
"""

import ast
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1] / "src"


def _load(path, names):
    tree = ast.parse((ROOT / path).read_text())
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in names)
            or (isinstance(n, ast.Assign) and any(getattr(t, "id", None) in names for t in n.targets))]
    ns = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), path, "exec"), ns)
    return ns


APP = _load("app.py", {"CHAINS", "pick_chain", "chain_note"})
CORE = _load("features_core.py", {"TASK_THREAD", "task_thread", "g_ref"})
CORE["g_ref"].update({"pick_chain": APP["pick_chain"], "CHAINS": APP["CHAINS"]})


def test_default_is_robinhood_on_pons():
    assert APP["pick_chain"]() == ("robinhood", "pons")
    assert APP["pick_chain"]("robinhood", "ascend") == ("robinhood", "pons")


def test_unknown_values_fall_back():
    assert APP["pick_chain"]("tron", "sunpump") == ("robinhood", "pons")
    assert APP["pick_chain"]("elysium", "nope") == ("elysium", "ascend")
    assert APP["pick_chain"]("elysium", "montra") == ("elysium", "montra")


def test_robinhood_prompt_unchanged():
    assert APP["chain_note"]("robinhood", "pons") == ""
    assert APP["chain_note"]() == ""
    assert CORE["task_thread"]() == CORE["TASK_THREAD"]


def test_elysium_prompt_names_chain_and_pad():
    note = APP["chain_note"]("elysium", "ascend")
    assert "Elysium" in note and "Ascend" in note and "HYPE" in note
    assert "Never mention Robinhood Chain or pons" in note
    assert "Montra" in APP["chain_note"]("elysium", "montra")


def test_elysium_thread_points_to_the_launchpad():
    t = CORE["task_thread"]("elysium", "montra")
    assert "montramarkets.xyz" in t and "Montra, Elysium" in t
    assert "ponsfamily.com" not in t and "pons, Robinhood Chain" not in t
    a = CORE["task_thread"]("elysium", "ascend")
    assert "app.ascendlaunch.xyz" in a


def test_bnb_chain_with_four_meme_and_flap():
    assert APP["pick_chain"]("bnb") == ("bnb", "fourmeme")
    assert APP["pick_chain"]("bnb", "flap") == ("bnb", "flap")
    assert APP["pick_chain"]("bnb", "ascend") == ("bnb", "fourmeme")
    note = APP["chain_note"]("bnb", "flap")
    assert "BNB Chain" in note and "Flap" in note and "people buy it with BNB" in note
    t = CORE["task_thread"]("bnb", "fourmeme")
    assert "four.meme" in t and "Four.meme, BNB Chain" in t and "ponsfamily.com" not in t


def test_solana_with_pumpfun_and_letsbonk():
    assert APP["pick_chain"]("solana") == ("solana", "pumpfun")
    assert APP["pick_chain"]("solana", "letsbonk") == ("solana", "letsbonk")
    note = APP["chain_note"]("solana", "pumpfun")
    assert "Solana" in note and "pump.fun" in note and "people buy it with SOL" in note
    t = CORE["task_thread"]("solana", "letsbonk")
    assert "letsbonk.fun" in t and "LetsBonk, Solana" in t and "ponsfamily.com" not in t


def test_robinhood_chain_with_flap():
    assert APP["pick_chain"]("robinhood", "flap") == ("robinhood", "flap")
    note = APP["chain_note"]("robinhood", "flap")
    assert "Robinhood Chain" in note and "Flap" in note
    t = CORE["task_thread"]("robinhood", "flap")
    assert "flap.sh" in t
