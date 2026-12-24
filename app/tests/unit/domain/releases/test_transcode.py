from domain.releases.transcode import reason_texts


def test_video_and_audio_codec_reasons() -> None:
    assert reason_texts(["VideoCodecNotSupported", "AudioCodecNotSupported"]) == [
        "браузер не вміє відео цього кодека",
        "браузер не вміє звук цього кодека",
    ]


def test_container_reason() -> None:
    assert reason_texts(["ContainerNotSupported"]) == [
        "браузер не вміє цей контейнер файлу"
    ]


def test_hdr_reason() -> None:
    assert reason_texts(["VideoRangeTypeNotSupported"]) == [
        "браузер не вміє HDR чи Dolby Vision цього файлу"
    ]


def test_unknown_code_is_named_as_is() -> None:
    assert reason_texts(["SomethingNew"]) == ["причина від Jellyfin: SomethingNew"]


def test_repeated_codes_are_listed_once() -> None:
    assert reason_texts(["AudioCodecNotSupported", "AudioCodecNotSupported"]) == [
        "браузер не вміє звук цього кодека"
    ]


def test_no_codes_no_reasons() -> None:
    assert reason_texts([]) == []
