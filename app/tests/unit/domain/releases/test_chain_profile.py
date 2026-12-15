"""Профіль ланцюга: дефолти конфігу й ефективний HDR (що реально покаже екран)."""

from domain.releases.chain_profile import ChainConfig, effective_hdr, load_chain_config
from domain.releases.release_parse import DvProfile, Hdr, ParsedRelease

WARN = "кольори можуть бути неправильні"


def cfg(**env: object) -> ChainConfig:
    return load_chain_config({k: str(v) for k, v in env.items()})


def rel(
    hdr: Hdr | None, profile: DvProfile | None = None, audio: str = ""
) -> ParsedRelease:
    return ParsedRelease("2160p", "web-dl", hdr, profile, False, audio, False)


def eff(release: ParsedRelease, **env: object) -> str:
    return effective_hdr(release, cfg(**env)).hdr


def test_defaults() -> None:
    assert cfg() == ChainConfig(
        dv=True,
        dv_p7="hdr10",
        hdr10plus=False,
        link_mbps=150,
        audio_passthrough=False,
        prefer="dv",
    )


def test_env_overrides() -> None:
    c = cfg(
        TORR_CHAIN_DV=0,
        TORR_CHAIN_DV_P7="dv",
        TORR_CHAIN_HDR10PLUS=1,
        TORR_CLIENT_LINK_MBPS=500,
        TORR_AUDIO_PASSTHROUGH=1,
        TORR_PREFER="hdr10",
    )
    assert c == ChainConfig(
        dv=False,
        dv_p7="dv",
        hdr10plus=True,
        link_mbps=500,
        audio_passthrough=True,
        prefer="hdr10",
    )


def test_unknown_p7_setting_falls_back_to_hdr10() -> None:
    assert cfg(TORR_CHAIN_DV_P7="whatever").dv_p7 == "hdr10"


def test_p8_is_dolby_vision() -> None:
    assert eff(rel("HDR10", "P8")) == "Dolby Vision"


def test_p5_is_dolby_vision() -> None:
    assert eff(rel(None, "P5")) == "Dolby Vision"


def test_p7_default_is_hdr10() -> None:
    assert eff(rel("HDR10", "P7")) == "HDR10"


def test_p7_with_dv_setting_is_dolby_vision() -> None:
    assert eff(rel("HDR10", "P7"), TORR_CHAIN_DV_P7="dv") == "Dolby Vision"


def test_hdr10plus_is_hdr10_by_default() -> None:
    assert eff(rel("HDR10+")) == "HDR10"


def test_hdr10plus_stays_when_chain_supports_it() -> None:
    assert eff(rel("HDR10+"), TORR_CHAIN_HDR10PLUS=1) == "HDR10+"


def test_hdr10_is_hdr10() -> None:
    assert eff(rel("HDR10")) == "HDR10"


def test_sdr_is_sdr() -> None:
    assert eff(rel("SDR")) == "SDR"


def test_dv_without_hdr_layer_and_without_profile_is_sdr() -> None:
    assert eff(rel(None)) == "SDR"


def test_dv_off_p8_is_hdr10() -> None:
    result = effective_hdr(rel("HDR10", "P8"), cfg(TORR_CHAIN_DV=0))
    assert (result.hdr, result.note) == ("HDR10", "")


def test_dv_off_p5_is_hdr10_with_warning() -> None:
    result = effective_hdr(rel(None, "P5"), cfg(TORR_CHAIN_DV=0))
    assert (result.hdr, result.note) == ("HDR10", WARN)


def test_no_note_for_normal_cases() -> None:
    assert effective_hdr(rel("HDR10", "P8"), cfg()).note == ""


def test_audio_does_not_change_the_result_without_passthrough() -> None:
    c = cfg()
    with_audio = effective_hdr(rel("HDR10", "P8", "TrueHD Atmos"), c)
    without_audio = effective_hdr(rel("HDR10", "P8", ""), c)
    assert with_audio == without_audio
