"""AbletonMcpAdapter 协议映射、SL_ 轨道安全清理与领域模型单元测试。"""

from __future__ import annotations

from typing import Any
import unittest

from sonaloom.bridge import AbletonMcpAdapter, AbletonMcpError, MidiNote


class FakeTransport:
    """内存模拟传输层：按顺序记录发出的协议命令并返回预设响应。"""

    def __init__(self, responses: dict[str, dict[str, Any]]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, command_type: str, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((command_type, params))
        return self.responses[command_type]


class TestAbletonMcpAdapter(unittest.TestCase):
    def test_handshake_and_session_info(self) -> None:
        transport = FakeTransport(
            {
                "get_script_info": {
                    "status": "success",
                    "result": {
                        "name": "AbletonMCP",
                        "script_version": "1.9.0",
                        "protocol_version": 1,
                        "port": 9877,
                        "capabilities": ["set_tempo", "create_midi_track"],
                    },
                },
                "get_session_info": {
                    "status": "success",
                    "result": {
                        "tempo": 146.0,
                        "track_count": 4,
                        "return_track_count": 2,
                        "is_playing": False,
                        "current_song_time": 0.0,
                    },
                },
            }
        )
        daw = AbletonMcpAdapter(transport=transport)

        info = daw.handshake()
        session = daw.get_session_info()

        self.assertEqual(info.name, "AbletonMCP")
        self.assertEqual(info.version, "1.9.0")
        self.assertEqual(session.tempo, 146.0)

    def test_delete_tracks_by_prefix_only_deletes_sl_tracks_in_reverse(self) -> None:
        transport = FakeTransport(
            {
                "get_tracks_overview": {
                    "status": "success",
                    "result": {
                        "tracks": [
                            {"track_index": 0, "name": "1-MIDI", "target_id": "id_0", "type": "midi"},
                            {"track_index": 1, "name": "SL_Drums", "target_id": "id_1", "type": "midi"},
                            {"track_index": 2, "name": "User_Vocal", "target_id": "id_2", "type": "audio"},
                            {"track_index": 3, "name": "SL_808", "target_id": "id_3", "type": "midi"},
                        ]
                    },
                },
                "edit_structure": {"status": "success", "result": {"deleted": True}},
            }
        )
        daw = AbletonMcpAdapter(transport=transport)

        deleted = daw.delete_tracks_by_prefix("SL_")

        self.assertEqual(deleted, ["SL_Drums", "SL_808"])
        # 必须先删高索引 3 再删低索引 1，且绝不触碰 1-MIDI 和 User_Vocal
        self.assertEqual(
            transport.calls[1:],
            [
                ("edit_structure", {"action": "delete_track", "track_index": 3, "target_id": "id_3"}),
                ("edit_structure", {"action": "delete_track", "track_index": 1, "target_id": "id_1"}),
            ],
        )

    def test_devices_and_mixer_commands(self) -> None:
        transport = FakeTransport(
            {
                "get_device_chain": {
                    "status": "success",
                    "result": {
                        "devices": [
                            {
                                "name": "OTT",
                                "class_name": "PluginDevice",
                                "parameters": [
                                    {
                                        "parameter_index": 1,
                                        "name": "Depth",
                                        "value": 0.3,
                                        "min": 0.0,
                                        "max": 1.0,
                                        "display": "30 %",
                                    }
                                ],
                            }
                        ]
                    },
                },
                "set_device_parameter": {"status": "success", "result": {"value": 0.25}},
                "get_mixer_state": {"status": "success", "result": {"target_id": "tok_track_5"}},
                "set_track_mixer": {"status": "success", "result": {"volume_db": -6.0}},
            }
        )
        daw = AbletonMcpAdapter(transport=transport)

        chain = daw.get_device_chain(track_index=5)
        daw.set_device_parameter(track_index=5, device_index=0, parameter_index=1, value=0.25)
        daw.set_track_mixer(track_index=5, volume_db=-6.0, sends={0: 0.2})

        self.assertEqual(chain[0].name, "OTT")
        self.assertEqual(
            transport.calls[3],
            (
                "set_track_mixer",
                {"track_index": 5, "target_id": "tok_track_5", "volume_db": -6.0, "sends": {"0": 0.2}},
            ),
        )

    def test_error_response_raises_ableton_mcp_error(self) -> None:
        transport = FakeTransport(
            {"set_tempo": {"status": "error", "message": "Tempo out of range"}}
        )
        daw = AbletonMcpAdapter(transport=transport)
        with self.assertRaises(AbletonMcpError):
            daw.set_tempo(999.0)


if __name__ == "__main__":
    unittest.main()
