"""Export the acoustic symbol and semantic tables used by the meow commands."""
from hashlib import sha256
from importlib.resources import files

from . import (
    action_exchange, codec, han_text, logic_indexed_wire, logic_packed_question, logic_packed_reply, logic_wire,
    logic_session_wire, meow_compact, meow_cue, meow_fec, text_wire,
)
from .logic import Arithmetic, COUNT_CALLS, COUNTING, MAX_DEFINITIONS, QUANTIFIERS, Order
from .lexicon import FIELD
from .logic_dialogue import (
    ASK, ASK_DEFINED, ASK_INDEXED, BINDINGS_DELTA, COMPACT_OPEN_FIELD, COMPACT_TURN_FIELD, DEFINE, DEFINITION_CALL,
    DEFINITION_REF, DEFINITIONS_FIELD, DOMAIN_NAMES, INDEXED_DEFINITIONS_FIELD, MAX_TURN_OFFSET, OPEN, REVISE,
    REVISION_FIELD, SCOPED_OPEN, SESSION, SUPPLY, SUPPLY_DELTA,
)
from .logic_exchange import ACTION, DOMAIN_ACTION, DOMAIN_FIELD, LEXICAL_ACTION
from .meow import COLORS, KINDS, NOTE, RATE
from .meow_chat import ACTS, CHAT_HEADER, TERMS, TEXT
from .meow_packet import HEADER, byte_symbols
from .speech import MEDIA


def _audio_profile(profile: meow_compact.MeowProfile) -> dict:
    return {
        "frames_per_symbol": profile.slot,
        "excerpt_frames": profile.excerpt or None,
        "excerpt_starts": list(profile.starts),
        "speeds": [1] if profile.natural else list(meow_compact.SPEEDS),
        "offsets": list(profile.offsets),
        "preamble": list(profile.preamble),
        "symbol": "8 * recording + offset_index" if profile.natural else
                  "16 * recording + 4 * speed_index + offset_index",
        "header": ["preamble", "control", "group_count_high", "group_count_low"]
                  + (["header_p", "header_q"] if profile.protected else []),
        "payload": "base64 digit values, each group of four represents three bytes",
        "control": "3 * profile + padding_bytes",
        "profiles": ["AWLP body without the 3-byte magic", "zlib AWLP body",
                     "symbolic logic", "zlib symbolic logic",
                     "symbolic logic with public word IDs", "zlib symbolic logic with public word IDs",
                     "compact text", "zlib compact text", "dense logic", "zlib dense logic",
                     "compact bindings", "zlib compact bindings", "compact questions", "zlib compact questions",
                     "compact session", "zlib compact session"],
    }


def export() -> dict:
    assets = files("awlp").joinpath("assets")
    sense_extension = {"msgpack_extension_type": logic_wire.SENSE_EXT, "bytes": 4,
                       "part_of_speech": list(logic_wire.SENSE_POS), "oewn2025_evidence_bit": 31}
    recordings = [
        {"number": index, "asset": f"meow-{index}.wav",
         "sha256": sha256(assets.joinpath(f"meow-{index}.wav").read_bytes()).hexdigest()}
        for index in range(meow_compact.NATURAL_CALLS)
    ]
    gentle_filter = {"type": "symmetric normalized Hann-windowed sinc",
                     "cutoff_hz": meow_compact.GENTLE_CUTOFF,
                     "taps": 2 * meow_compact.GENTLE_HALF_TAPS + 1,
                     "original_gain": meow_compact.GENTLE_ORIGINAL_GAIN,
                     "linear_fade_samples": meow_compact.GENTLE_HALF_TAPS,
                     "peak_pcm": meow_compact.GENTLE_PEAK}
    rhythmic = meow_compact.RHYTHM
    brief = {"sense_extension": sense_extension, "recordings": recordings, "filter": gentle_filter,
             "excerpt_edge_fade": {"shape": "squared sine", "frames": meow_compact.BRIEF_FADE},
             "minimum_tail_frames": meow_compact.BRIEF.tail_guard}
    correction = {"field_polynomial": meow_fec.POLYNOMIAL, "payload_block_data": meow_fec.BLOCK_DATA,
                  "payload_columns": meow_fec.STRIDE, "checks_per_column": meow_fec.CHECKS,
                  "header_checks": meow_fec.CHECKS}
    return {
        "codebook_version": 1,
        "audio": {"sample_rate_hz": RATE, "channels": 1, "sample_width_bytes": 2,
                  "frames_per_symbol": NOTE},
        "symbols": [
            {"number": index, "bits": format(index, "02b"), "asset": f"meow-{index}.wav",
             "sha256": sha256(assets.joinpath(f"meow-{index}.wav").read_bytes()).hexdigest()}
            for index in range(4)
        ],
        "color": {
            "turns": list(KINDS),
            "values": list(COLORS),
            "frame": ["turn", "color", "check"],
            "check": {"modulus": 4, "weights": [2, 1], "offset": 1},
        },
        "chat": {
            "prefix": [CHAT_HEADER],
            "clause": ["act", "argument"],
            "clause_counts": [1, 2],
            "check": {"modulus": 4, "sum": "all preceding symbols"},
            "acts": [
                {"number": number, "name": act, "arguments": [
                    {"number": index, "name": term, "zh": TEXT[act][term]}
                    for index, term in enumerate(TERMS[act])
                ]}
                for number, act in enumerate(ACTS)
            ],
        },
        "packet": {
            "prefix": list(HEADER),
            "payload": "AWLP canonical v1 frame",
            "awlp_version": codec.MAGIC[-1],
            "payload_limit_bytes": codec.LIMIT,
            "kinds": [{"number": i, "name": kind, "required_fields": list(codec.REQUIRED[kind])}
                      for i, kind in enumerate(codec.KINDS)],
            "fields": list(codec.FIELDS),
            "byte_symbols": {format(byte, "02x"): list(byte_symbols(byte)) for byte in range(256)},
        },
        "compact_meow": _audio_profile(meow_compact.STANDARD),
        "short_meow": {**_audio_profile(meow_compact.SHORT), "sense_extension": sense_extension},
        "natural_meow": {**_audio_profile(meow_compact.NATURAL), "sense_extension": sense_extension,
                         "recordings": recordings,
                         "pcm_scale": {"numerator": 10_000, "denominator": 14_000}},
        "gentle_meow": {**_audio_profile(meow_compact.GENTLE), "sense_extension": sense_extension,
                        "recordings": recordings, "filter": gentle_filter},
        "single_meow": {
            "profile": meow_cue.PROFILE,
            "cues": {cue: recordings[index] for cue, index in meow_cue.CUES.items()},
            "filter": gentle_filter,
            "sender": {"gain": meow_cue.SEND_GAIN, "leading_silence_samples": meow_cue.LEAD_SAMPLES,
                       "trailing_silence_samples": meow_cue.TAIL_SAMPLES,
                       "edge_fade_samples": meow_cue.SEND_FADE, "edge_fade": "squared sine"},
            "calls_per_cue": 1,
            "max_capture_seconds": meow_cue.MAX_SECONDS,
            "framing": "one isolated acoustic cue; no checksum or session identity",
        },
        "rhythmic_meow": {**_audio_profile(rhythmic), "sense_extension": sense_extension,
                          "recordings": recordings, "filter": gentle_filter, "frames_per_symbol": None,
                          "frames_by_symbol": [rhythmic.call_samples(code) for code in range(64)],
                          "decision_frames": rhythmic.analysis_samples, "minimum_tail_frames": rhythmic.tail_guard,
                          "length_quantum_frames": meow_compact.SYNC_STEP},
        "brief_meow": {**_audio_profile(meow_compact.BRIEF), **brief},
        "protected_brief_meow": {**_audio_profile(meow_compact.PROTECTED_BRIEF), **brief,
                                 "error_correction": correction},
        "protected_meow": {**_audio_profile(meow_compact.PROTECTED), "sense_extension": sense_extension,
                           "error_correction": correction},
        "compact_text": {
            "formats": {"raw": meow_compact.TEXT_RAW, "zlib": meow_compact.TEXT_ZLIB},
            "fields": ["flags_u8", "id_u32_be", "optional_context_u32_be", "text", "canonical_crc_u32_be"],
            "flags": {"context_present": text_wire.CONTEXT, "utf16_le": text_wire.UTF16, "han": text_wire.HAN,
                      "default_text_encoding": "utf-8"},
            "han": {"common_start": han_text.COMMON_START, "common_characters_in_order": han_text.COMMON,
                    "grid_start": han_text.GRID_START, "grid_end_exclusive": han_text.GRID_STOP,
                    "grid_charset": "GB2312", "grid_byte_offset": han_text.ROW_START,
                    "grid_rows": han_text.ROWS, "grid_columns": han_text.COLUMNS,
                    "utf8_two_byte_escape": han_text.UTF8_PAIR},
            "awlp": {"version": 1, "kind": "data", "media": MEDIA},
        },
        "logic": {
            "action": ACTION,
            "lexical_action": LEXICAL_ACTION,
            "lexicon_field": FIELD,
            "compact_session": {
                "formats": {"raw": meow_compact.SESSION_RAW, "zlib": meow_compact.SESSION_ZLIB},
                "open_lexicon_fingerprint": logic_session_wire.OPEN_LEXICON_V1.hex(),
                "word_extension": logic_session_wire.OPEN_WORD,
                "words_by_index": list(logic_session_wire._words()[0]),
                "opening_flags": list(logic_wire.OPEN_CAPABILITIES),
                "turn_tokens": list(logic_wire.TURN_TYPES),
                "context_relative_base": logic_wire.TURN_OFFSET_TOKEN,
                "context_adjacent_base": logic_wire.TURN_ADJACENT_TOKEN,
            },
            "domain_question": {"action": DOMAIN_ACTION, "field": DOMAIN_FIELD,
                                "native_marker": logic_wire.DOMAIN_MARKER,
                                "envelope": ["marker", "lexicon_fingerprint", "domain_fingerprint",
                                             "id", "context", "ask", "bind?", "with?"]},
            "compact_bindings": {
                "formats": {"raw": meow_compact.BINDINGS_RAW, "zlib": meow_compact.BINDINGS_ZLIB},
                "native_marker": logic_wire.BINDINGS_MARKER,
                "envelope": ["marker", "id", "context", "columns", "rows", "session?"],
                "row": ["mask", "members_in_column_order", "present_evidence"],
                "states_in_bits_0_1": list(logic_wire.STATES[:4]),
                "evidence_at_bits_2_to_4": list(logic_wire.BINDING_EVIDENCE),
                "packed_replies": {
                    "marker": logic_packed_reply.MARKER,
                    "states_in_bits_0_2": list(logic_wire.STATES),
                    "evidence_at_bits_3_to_5": list(logic_wire.BINDING_EVIDENCE),
                    "session_bit": 6,
                    "relative_ids_bit": 7,
                    "proof_escape": logic_packed_reply.EVIDENCE_ESCAPE,
                    "members_and_formulas": "logic.compact_questions.packed",
                },
            },
            "compact_questions": {
                "formats": {"raw": meow_compact.QUESTION_RAW, "zlib": meow_compact.QUESTION_ZLIB},
                "native_marker": logic_wire.QUESTION_MARKER,
                "envelope": ["marker", "variable_names", "indexed_question"],
                "variable_extension": {"type": logic_wire.VARIABLE_EXT, "bytes": 1},
                "public_domain_bits": list(logic_wire.PUBLIC_DOMAINS),
                "public_domains": {name: list(members) for name, members in logic_wire.PUBLIC_DOMAINS.items()},
                "public_domain_fingerprints": {mask: digest.hex() for mask, digest in
                                               logic_wire.PUBLIC_DOMAIN_MASKS.items()},
                "packed": {
                    "marker": logic_packed_question.MARKER,
                    "action_types_in_flag_order": list(logic_packed_question.ACTION_TYPES),
                    "action_flag_shift": logic_packed_question.ACTION_SHIFT,
                    "flag_bits": {"context": 0, "bind": 1, "with": 2},
                    "word_table": list(logic_wire.PACKED_QUESTION_TABLES[0]),
                    "following_variable_ids": list(logic_packed_question.VARIABLE_WORDS),
                    "formula_operators_from_64": list(logic_packed_question.OPERATIONS),
                    "term_arithmetic_from_160": list(logic_packed_question.ARITHMETIC),
                    "custom_predicate": logic_packed_question.CUSTOM_PREDICATE,
                    "custom_integer_term": logic_packed_question.INTEGER,
                    "custom_text_term": logic_packed_question.TEXT,
                },
            },
            "dialogue": {"opening": OPEN, "ask": ASK, "supply": SUPPLY, "identifier_field": SESSION,
                         "native_marker": -3, "scoped_opening": SCOPED_OPEN,
                         "domain_names_field": DOMAIN_NAMES, "domain_fingerprint_field": DOMAIN_FIELD,
                         "scoped_opening_token": 7, "scoped_ready_token": 8,
                         "delta_supply": SUPPLY_DELTA, "delta_supply_token": 9,
                         "delta_state": BINDINGS_DELTA, "delta_reply_token": 10,
                         "delta_envelope": ["marker", "subtype", "session", "id", "context",
                                            "base_reply_id", "changed_rows", "expanded_frame_crc32"],
                         "revision": {"action": REVISE, "capability_field": REVISION_FIELD, "capability_value": 1,
                                      "request_token": 11, "ready_token": 12, "scoped_ready_token": 13,
                                      "request_envelope": ["marker", "subtype", "session", "id", "context",
                                                           "remove", "add"]},
                         "definitions": {
                             "capability_field": DEFINITIONS_FIELD, "capability_value": 1,
                             "define_action": DEFINE, "ask_defined_action": ASK_DEFINED,
                             "confirmation_state": "defined", "reference_field": DEFINITION_REF,
                             "define_token": logic_wire.DEFINE_TOKEN, "defined_token": logic_wire.DEFINED_TOKEN,
                             "ask_defined_token": logic_wire.ASK_DEFINED_TOKEN,
                             "reference": "id of the latest successful definition acknowledgement",
                             "digest": "first 16 bytes of SHA-256; lowercase hex in the canonical frame",
                             "indexing": {
                                 "capability_field": INDEXED_DEFINITIONS_FIELD,
                                 "action": ASK_INDEXED, "native_token": logic_wire.ASK_INDEXED_TOKEN,
                                 "formula_call": [DEFINITION_CALL, "zero_based_definition_index", "arguments..."],
                                 "packed_marker": logic_indexed_wire.MARKER,
                                 "packed_connectives": list(logic_indexed_wire.CONNECTIVES),
                                 "packed_word_table": list(logic_wire.PUBLIC_WORDS),
                             },
                         },
                         "compact_turns": {
                             "capability_field": COMPACT_TURN_FIELD, "capability_value": 1,
                             "ready_token": logic_wire.COMPACT_READY_TOKEN,
                             "eligible_subtypes": list(logic_wire.TURN_TYPES),
                             "offset_subtype_base": logic_wire.TURN_OFFSET_TOKEN,
                             "adjacent_subtype_base": logic_wire.TURN_ADJACENT_TOKEN,
                             "id_modulus": 2**32, "max_offset": MAX_TURN_OFFSET,
                             "offset_envelope": ["marker", "subtype", "session", "id_offset", "context_offset",
                                                 "body..."],
                             "adjacent_envelope": ["marker", "subtype", "session", "id_offset", "body..."],
                         },
                         "compact_open": {
                             "capability_field": COMPACT_OPEN_FIELD, "capability_value": 1,
                             "hello_token": logic_wire.FAST_OPEN_TOKEN, "ready_token": logic_wire.FAST_READY_TOKEN,
                             "capability_bits_in_order": list(logic_wire.OPEN_CAPABILITIES),
                             "hello_envelope": ["marker", "subtype", "session", "flags", "sender", "lexicon",
                                                "scope?"],
                             "ready_envelope": ["marker", "subtype", "session", "flags", "reply_id_or_nil",
                                                "lexicon", "scope?"],
                             "public_lexicon_fingerprints": [item.hex() for item in logic_wire.PUBLIC_FINGERPRINTS],
                             "custom_scope": ["sorted_domain_names", "fingerprint"],
                         }},
            "actions": {"request": action_exchange.ACTION, "native_marker": logic_wire.ACTION_MARKER,
                        "envelope": ["marker", "id", "do", "args", "when?", "context?", "fingerprint?"]},
            "required": ["ask"],
            "optional": ["bind", "with", "define"],
            "definitions": {"fields": ["name", "params", "body"], "max_definitions": MAX_DEFINITIONS,
                            "marker": logic_wire.DEFINITION_MARKER,
                            "envelope": ["marker", "question_without_definitions", "declarations"],
                            "declaration": ["name", "params", "symbolic_body"]},
            "connectives": ["and", "or", "not", "implies", "iff"],
            "quantifiers": list(QUANTIFIERS),
            "counting_calls": COUNT_CALLS,
            "count_operator_extension": {"type": logic_wire.COUNT_OPERATOR_EXT, "operators_by_index": list(COUNTING)},
            "comparisons": ["eq", *Order],
            "arithmetic": list(Arithmetic),
            "truth_states": ["true", "false", "both", "unknown"],
            "operator_tokens": dict(logic_wire.TOKENS),
            "answer_state_tokens": {state: index for index, state in enumerate(logic_wire.STATES)},
            "word_extension": {"type": logic_wire.WORD_EXT, "strings_by_index": list(logic_wire.PUBLIC_WORDS)},
            "dense_words": {
                "formats": {"raw": meow_compact.DENSE_RAW, "zlib": meow_compact.DENSE_ZLIB},
                "negative_fixint": "-1 - index",
                "strings_by_index": list(logic_wire.DENSE_WORDS),
                "literal_integer_extension": {"type": logic_wire.DENSE_INTEGER_EXT, "data": "absolute value"},
                "unchanged": ["first envelope value", "map keys"],
            },
            "premise_extension": {"type": logic_wire.PREMISE_EXT, "number_range": [0, 127]},
            "fingerprint_extension": {"type": logic_wire.PUBLIC_FINGERPRINT_EXT,
                                      "values_by_index": [fp.hex() for fp in logic_wire.PUBLIC_FINGERPRINTS]},
            "evidence_list_extension": {"type": logic_wire.EVIDENCE_LIST_EXT,
                                        "ranges": {"f": [0, 63], "r": [64, 127], "premise:": [128, 255]}},
        },
    }
