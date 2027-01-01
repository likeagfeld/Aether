#!/usr/bin/env python3
"""Break br_pad.h, hook.c or br_logic.h one way at a time and check that a named test fails each time (needs a host
cc for the pad and team-rule cases).

  python3 prove_fail.py"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_br as t  # noqa: E402


def logic_mutants():
    """prove_fail_logic.py's MUTANTS (the team rules' own nine), read without running it."""
    import ast
    tree = ast.parse((HERE / "prove_fail_logic.py").read_text())
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "MUTANTS")
    return ast.literal_eval(node.value)


LOGIC_MUTANTS = logic_mutants()

P = "br_pad.h"
PAD_MUTATIONS = [   # (test_br.Pad case, old, new)
    ("test_p1_has_landed_once_out_of_the_waits_and_the_drop_in", "st != 0x0B && ", ""),
    ("test_p1_has_landed_once_out_of_the_waits_and_the_drop_in", "return st != BR_ST_WAIT", "return st != 0x1C"),
    ("test_every_button_maps_both_ways", "(g & 0x000F) << 12", "(g & 0x000F) << 11"),
    ("test_every_button_maps_both_ways", "(g & 0x1000) >> 9", "(g & 0x1000) >> 8"),
    ("test_every_button_maps_both_ways", "(w & 0x00F0) << 4", "(w & 0x00F0) << 3"),
    ("test_sync_absent_and_a_leave_never_reach_the_game_as_buttons",
     "    if (w == BR_WIRE_SYNC || w == BR_WIRE_ABSENT)\n        return 0;\n", ""),
    ("test_sync_absent_and_a_leave_never_reach_the_game_as_buttons",
     "        g &= (unsigned short)~BR_START;\n", ""),
    ("test_lr_held_is_hidden_and_teleports_once_on_the_thirtieth_step", "        g &= (unsigned short)~BR_LR;\n", ""),
    ("test_lr_held_is_hidden_and_teleports_once_on_the_thirtieth_step",
     "#define BR_TELEPORT_STEPS (3 * BR_STEPS_PER_S / 2)", "#define BR_TELEPORT_STEPS (3 * BR_STEPS_PER_S / 2 + 1)"),
    ("test_a_long_hold_teleports_once_and_a_new_hold_again", "p->lr[seat] < BR_TELEPORT_STEPS + 1 && ", ""),
    ("test_a_long_hold_teleports_once_and_a_new_hold_again", "        p->lr[seat] = 0;\n", ""),
    ("test_one_of_l_or_r_reaches_the_game", "if ((g & BR_LR) == BR_LR)", "if (g & BR_LR)"),
    ("test_each_seat_has_its_own_edge_and_count", "*edge = (unsigned short)(g & ~p->held[seat]);",
     "*edge = (unsigned short)g;"),
    ("test_each_seat_has_its_own_edge_and_count", "    p->held[seat] = (unsigned short)g;\n", ""),
    ("test_a_nonce_is_never_idle_sync_absent_or_a_leave", "n &= (unsigned short)~0x0100;", ";"),
    ("test_a_nonce_is_never_idle_sync_absent_or_a_leave", "return n ? n : 0x0001;", "return n;"),
    ("test_the_probe_finds_the_seat_holding_the_nonce_alone", "if (s0 == n && s1 != n)", "if (s0 == n)"),
    ("test_the_probe_finds_the_seat_holding_the_nonce_alone", "if (s1 == n && s0 != n)", "if (s1 == n)"),
    ("test_the_probe_finds_the_seat_holding_the_nonce_alone", "unsigned int n = br_up(nonce, 0);",
     "unsigned int n = nonce;"),
    ("test_a_nonce_goes_up_in_the_button_word_with_no_stick", "(wire & 0xFFFF) << 16 | (stick & 0xFFFF)",
     "(wire & 0xFFFF) | (stick & 0xFFFF) << 16"),
    ("test_a_nonce_goes_up_in_the_button_word_with_no_stick", "(wire & 0xFFFF) << 16 | (stick & 0xFFFF)",
     "(wire & 0xFFFF) << 16 | (stick & 0xFF00)"),
    ("test_every_button_maps_both_ways", "    w >>= 16;\n", ""),
    ("test_a_3d_pad_in_analog_mode_sends_its_stick_without_the_low_2_bits", "(x & 0xFC) << 8", "(x & 0xFF) << 8"),
    ("test_a_3d_pad_in_analog_mode_sends_its_stick_without_the_low_2_bits", "| (y & 0xFC) | 1 : 0", "| (y & 0xFC) : 0"),
    ("test_a_3d_pad_in_analog_mode_sends_its_stick_without_the_low_2_bits", "return t == 7 ?", "return t ?"),
    ("test_each_seat_reads_analog_only_from_a_pad_with_a_stick", "if (w >= BR_WIRE_ABSENT || !(w & 1)) {",
     "if (!(w & 1)) {"),
    ("test_each_seat_reads_analog_only_from_a_pad_with_a_stick", "if (w >= BR_WIRE_ABSENT || !(w & 1)) {",
     "if (w >= BR_WIRE_ABSENT || !(w & 0xFFFF)) {"),
    ("test_each_seat_reads_analog_only_from_a_pad_with_a_stick", "*x = (unsigned char)(w >> 8 & 0xFC);",
     "*x = (unsigned char)(w >> 16 & 0xFC);"),
    ("test_each_seat_reads_analog_only_from_a_pad_with_a_stick", "*y = (unsigned char)(w & 0xFC);",
     "*y = (unsigned char)w;"),
    ("test_each_seat_reads_analog_only_from_a_pad_with_a_stick", "        *x = *y = 0x80;\n", "        *x = *y = 0;\n"),
    ("test_each_seat_reads_analog_only_from_a_pad_with_a_stick", "        return 0;\n    }\n    *x =",
     "        return 1;\n    }\n    *x ="),
    ("test_one_pool_from_the_games_two_counts", "if (c0 < pool || c1 < pool)", "if (c0 < pool)"),
    ("test_one_pool_from_the_games_two_counts", "*g1 = c1 > pool && c1 != c0 ? c1 - pool : 0;", "*g1 = 0;"),
    ("test_one_pool_from_the_games_two_counts", " && c1 != c0 ? c1", " ? c1"),
    ("test_one_pool_from_the_games_two_counts", "base = c0 < c1 ? c0 : c1;", "base = c0;"),
    ("test_the_voice_bits_are_no_button", "(lines & 1) << 1 | (ended", "(lines & 1) << 2 | (ended"),
    ("test_the_position_poll_passes_when_every_seat_passed_this_line", "(p0 & 6) == want", "(p0 & 4)"),
    ("test_the_position_poll_passes_when_every_seat_passed_this_line", "(p1 & 6) == want", "(p1 & 2)"),
    ("test_either_seats_start_skips_a_movie_and_nothing_else", "(e0 | e1) & BR_START", "e0 & BR_START"),
    ("test_either_seats_start_skips_a_movie_and_nothing_else", "(e0 | e1) & BR_START", "(e0 | e1) & 0x00F0"),
    ("test_a_movie_is_over_when_every_seat_is_over", "w0 >= BR_WIRE_ABSENT && w1 >= BR_WIRE_ABSENT",
     "w0 >= BR_WIRE_ABSENT || w1 >= BR_WIRE_ABSENT"),
    ("test_a_movie_is_over_when_every_seat_is_over", "w0 >= BR_WIRE_ABSENT && w1", "w0 == BR_WIRE_SYNC && w1"),
    ("test_the_position_poll_passes_when_every_seat_passed_this_line", "(lines & 1) << 1 | BR_VOICE_POS",
     "BR_VOICE_POS"),
    ("test_the_voice_wait_ends_when_every_seat_ended_this_line", "(f0 == BR_VOICE_ANY || f0 == want) && ",
     ""),
    ("test_the_voice_wait_ends_when_every_seat_ended_this_line", "f1 == BR_VOICE_ANY || f1 == want",
     "f1 == BR_VOICE_ANY || (f1 & 1)"),
    ("test_the_voice_wait_ends_when_every_seat_ended_this_line", "(f0 == BR_VOICE_ANY || ", "(0 || "),
]

SOURCE_MUTATIONS = [   # (test_br.Source case, old text in hook.c, new text)
    ("test_vblank_steps_neither_rng_nor_field_counts_in_a_session",
     "    {0x0600657C, 0x06024334, (unsigned long)hook_vbl_entry},    /* VBlank-In's RNG call (off): every field, first */\n", ""),
    ("test_each_pad_step_restarts_the_vblank_leaves_count", "    vb.quiet = 0;\n", ""),
    ("test_the_code_above_the_pool_cap_is_copied_at_boot", "    BOOT_COPY(hcode);\n", ""),
    ("test_vblank_steps_neither_rng_nor_field_counts_in_a_session",
     "    {0x06006558, 0x7001, 0x7000},                               /* VBlank-In: GBR+0x228 += 1 */\n", ""),
    ("test_each_step_moves_the_rng_once_and_the_counts_by_the_frame", "    CALL(0x06024334)();\n", ""),
    ("test_each_step_moves_the_rng_once_and_the_counts_by_the_frame", "    G32(0x228) += G8(2) + 1;\n",
     "    G32(0x228) += 1;\n"),
    ("test_arming_seeds_the_rng_and_zeroes_the_counts", "    RNG_STATE = G.seed;\n", ""),
    ("test_arming_seeds_the_rng_and_zeroes_the_counts", "G32(0x0C) = G32(0x228) = G32(0x30C) = 0;",
     "G32(0x228) = G32(0x30C) = 0;"),
    ("test_the_voice_wait_is_the_sessions", "        done = br_voice_done(G.voice, G.vflag[0], G.vflag[1]);\n", ""),
    ("test_the_voice_wait_is_the_sessions", "        G.voice++;\n", ""),
    ("test_the_voice_wait_is_the_sessions", "br_voice_bits(G.voice, !playing)", "br_voice_bits(G.voice, 1)"),
    ("test_every_generator_and_the_clock_start_alike", "    W32(RNG2) = W32(RNG2 + 4) = 0;", ""),
    ("test_every_generator_and_the_clock_start_alike", "    RNG3 = G.seed ^ 0x075BCD15;", ""),
    ("test_every_generator_and_the_clock_start_alike", "    if (S.armed)" + chr(10) + "        rtc();", ""),
    ("test_loads_never_step", "    0x0601DF18,                     /* the mission frame */\n",
     "    0x0601DF18, 0x0601CBDE,         /* the mission frame */\n"),
    ("test_each_player_reads_its_own_camera", "& 0x80 ? 1 : 0] + CAM_GBR", "& 0x80 ? 0 : 0] + CAM_GBR"),
    ("test_each_player_reads_its_own_camera",
     "    {0x0602AA44, PLAYER, (unsigned long)hook_player_entry},     /* ... and when it returns to it */\n", ""),
    ("test_the_cameras_are_left_after_both_ran", "    cam_leave();\n    G.cam_ran = 1;", "    G.cam_ran = 1;"),
    ("test_the_simulation_keeps_the_agreed_camera", "    cam_load(cam_img[0]);                     /* the agreed", "    cam_load(cam_img[1]);                     /* the agreed"),
    ("test_the_simulation_keeps_the_agreed_camera", "    view_matrix(cam_img[br_view_seat(G.seat)]);", "    view_matrix(cam_img[0]);"),
    ("test_the_view_readers_take_this_consoles_camera", "    {0x06009A36, 0xC560, 0xC5BA},", ""),
    ("test_the_view_readers_take_this_consoles_camera", "    {0x060376DC, 0xC62E, 0xC6DB},", ""),
    ("test_the_view_readers_take_this_consoles_camera", "    {0x06034AAC, 0x060FB0A0, (unsigned long)&view_ptr},", ""),
    ("test_the_polygon_pool_is_capped_below_the_home", "cmp/hi r12,r9", "cmp/hi r9,r9"),
    ("test_a_full_polygon_pool_goes_on_in_its_second_area", "cmp/eq r12,r9\\n  bt 5f", "cmp/eq r9,r12\\n  bf 5f"),
    ("test_a_full_polygon_pool_goes_on_in_its_second_area", '#define POOL_MORE "0x0029DC20"', '#define POOL_MORE "0x0029DA00"'),
    ("test_a_full_polygon_pool_goes_on_in_its_second_area", '#define POOL_MORE_END "0x0029F000"', '#define POOL_MORE_END "0x0029F008"'),
    ("test_a_full_polygon_pool_goes_on_in_its_second_area", "20: mov.l 23f,r9\\n  bra 21b", "20: mov.l 23f,r9\\n  bra 5f"),
    ("test_the_polygon_pool_is_capped_below_the_home",
     "    {0x06037A9C, POOL_BUCKETS, (unsigned long)pool_b},", ""),
    ("test_a_teleport_brings_its_camera", "            cam_img[seat][i] = cam_img[!seat][i];", ""),
    ("test_a_teleport_brings_its_camera", "        cam_leave();                        /*", "        (void)0;   /*"),
    ("test_the_position_poll_is_the_sessions", "        return br_voice_pos_done(G.voice, G.vpos[0], G.vpos[1]);",
     "        return voice_pos(at);"),
    ("test_the_position_poll_is_the_sessions", "(G.passed ? BR_VOICE_POS : 0)", "0"),
    ("test_a_hit_with_no_crystals_downs_the_seat_unless_its_partner_is_down", "    G.down[seat] = 1;", ""),
    ("test_fire_explosions_and_enemies_hurt_the_player_they_touch", r"  jsr @r0\n  mov.l r4,@r14\n", r"  jsr @r0\n  nop\n"),
    ("test_fire_explosions_and_enemies_hurt_the_player_they_touch", r"  rts\n  mov.l r2,@r14\n", r"  rts\n  nop\n"),
    ("test_fire_explosions_and_enemies_hurt_the_player_they_touch", "{0x06046DCA, 0x6442, 0x6493}, ", ""),
    ("test_fire_explosions_and_enemies_hurt_the_player_they_touch", "{0x060423EC, 0x400B, 0x4E0B},", ""),
    ("test_fire_explosions_and_enemies_hurt_the_player_they_touch", "{0x06043CBC, 0xD417, 0xDE17}", "{0x06043CBC, 0xD417, 0xD417}"),
    ("test_fire_explosions_and_enemies_hurt_the_player_they_touch",
     "    {0x06046E24, 0x060FB064, (unsigned long)hurt_touch},\n", ""),
    ("test_fire_explosions_and_enemies_hurt_the_player_they_touch", " || apply16(touch16, NTOUCH, 1)", ""),
    ("test_a_hit_with_no_crystals_downs_the_seat_unless_its_partner_is_down",
     " || br_down_ends(&G.team, G.down[!seat])) {", ") {"),
    ("test_a_hit_with_no_crystals_downs_the_seat_unless_its_partner_is_down",
     " || br_down_ends(&G.team, G.down[!seat])) {", " || G.down[!seat]) {"),
    ("test_the_team_steps_the_rules_and_shares_the_pool", "                teleport(s);", "                ;"),
    ("test_the_team_steps_the_rules_and_shares_the_pool", "    CRYSTALS(STATS_P1) = CRYSTALS(STATS_P2) = CRYSTALS(STATS_P2V) = G.team.pool;",
     "    CRYSTALS(STATS_P2) = CRYSTALS(STATS_P2V) = G.team.pool;"),
    ("test_the_team_steps_the_rules_and_shares_the_pool", "        if (G.down[s])", "        if (0)"),
    ("test_objects_run_near_either_players_camera", "    {0x0603C064, NEAR_A, (unsigned long)near_a},", ""),
    ("test_objects_run_near_either_players_camera", "    near_cell[1] = (unsigned long)cam_img[1];", "    near_cell[1] = (unsigned long)cam_img[0];"),
    ("test_objects_run_near_either_players_camera", "    near_cell[3] = P2_OBJ >= 0x06000000 && P2_OBJ < 0x06100000 ? P2_OBJ : P1_OBJ;", "    near_cell[3] = P1_OBJ;"),
    ("test_objects_are_seen_from_either_players_camera", "    {0x0603ACBC, LOS_CAM, (unsigned long)los_a},", ""),
    ("test_objects_are_seen_from_either_players_camera", "mov.l 6f,r2" + chr(92) + "n  add #4,r2", "mov.l 6f,r2" + chr(92) + "n  add #0,r2"),
    ("test_the_area_window_follows_p1s_camera_copy_in_a_session", "bt 3f\\n  mov.l 4f,r4", "bt 3f\\n  mov.l 2f,r4"),
    ("test_the_area_window_follows_p1s_camera_copy_in_a_session", "    {0x06018600, 0x8903C443, (unsigned long)hook_ref},", ""),
    ("test_a_cell_outside_the_map_is_a_wall", "    {0x0603D470, 0xC51B20DE, (unsigned long)cell_q},", ""),
    ("test_a_pit_downs_either_seat", "    {0x0601DE80, SCENE_SET, (unsigned long)hook_death_entry},", ""),
    ("test_a_pit_downs_either_seat", "    {0x060196DC, PIT_BOX, (unsigned long)hook_box_entry},", ""),
    ("test_a_pit_downs_either_seat", "        P1_OBJ = P2_OBJ;\n        cam_call(fn, obj);", "        cam_call(fn, obj);"),
    ("test_a_pit_downs_either_seat", "    if (!G.down[0])", "    if (1)"),
    ("test_the_game_knows_two_players_in_play", "    G8(0x18) = 1;", "    G8(0x18) = 0;"),
    ("test_the_game_knows_two_players_in_play", "CRYSTALS(STATS_P2) = CRYSTALS(STATS_P2V) = G.team.pool;", "CRYSTALS(STATS_P2) = G.team.pool;"),
    ("test_no_nonce_reaches_the_game_after_the_probe", "        G.drain--;\n        w[0] = w[1] = 0;", "        G.drain--;"),
    ("test_no_nonce_reaches_the_game_after_the_probe", "            G.drain = BR_DRAIN_RUNS;", "            G.drain = 0;"),
    ("test_no_nonce_reaches_the_game_after_the_probe", "w[G.seat] == br_up(G.nonce, 0)", "w[G.seat] == G.nonce"),
    # analog: the 4-byte pad, this console's stick up, each seat's from the run into the game
    ("test_the_pads_are_four_bytes", "#define LS_PADW  4\n", "#define LS_PADW  2\n"),
    ("test_this_consoles_stick_is_read_from_its_own_pad_before_the_sessions_go_in",
     "G.stick = PAD_TYPE[i] == 7 ? br_stick(7, AX_X[i], AX_Y[i]) : 0;", "G.stick = br_stick(7, AX_X[i], AX_Y[i]);"),
    ("test_this_consoles_stick_is_read_from_its_own_pad_before_the_sessions_go_in",
     "G.stick = PAD_TYPE[i] == 7 ? br_stick(7, AX_X[i], AX_Y[i]) : 0;",
     "G.stick = PAD_TYPE[0] == 7 ? br_stick(7, AX_X[0], AX_Y[0]) : 0;"),
    ("test_this_consoles_stick_is_read_from_its_own_pad_before_the_sessions_go_in", "    G.stick = 0;\n", ""),
    ("test_this_consoles_stick_is_read_from_its_own_pad_before_the_sessions_go_in",
     "#define AX_Y       ((volatile unsigned char *)0x060FF05E)", "#define AX_Y       ((volatile unsigned char *)0x060FF06A)"),
    ("test_a_call_that_parses_no_pads_keeps_this_consoles_pad", "    if (S.armed)\n        PAD_TYPE[0] = BR_NO_PARSE;\n",
     ""),
    ("test_a_call_that_parses_no_pads_keeps_this_consoles_pad", "    if (PAD_TYPE[0] != BR_NO_PARSE) {",
     "    if (1) {"),
    ("test_a_call_that_parses_no_pads_keeps_this_consoles_pad", "#define BR_NO_PARSE 0xFF", "#define BR_NO_PARSE 0x03"),
    ("test_the_stick_goes_up_with_the_button_word", "(G.passed ? BR_VOICE_POS : 0)), G.stick);",
     "(G.passed ? BR_VOICE_POS : 0)), 0);"),
    ("test_the_stick_goes_up_with_the_button_word", "br_up(br_wire(G.local), G.stick);", "br_up(br_wire(G.local), 0);"),
    ("test_the_stick_goes_up_with_the_button_word", "S.local = G.probe ? br_up(G.nonce, 0) : br_up((unsigned short)",
     "S.local = G.probe ? G.nonce : br_up((unsigned short)"),
    ("test_each_seat_is_analog_from_its_own_bundle_and_a_downed_ranger_is_still", "br_axes(G.down[s] ? 0 : w[s],",
     "br_axes(w[s],"),
    ("test_each_seat_is_analog_from_its_own_bundle_and_a_downed_ranger_is_still",
     "        G.ana[s] = (unsigned char)br_axes(G.down[s] ? 0 : w[s], &G.ax[s], &G.ay[s]);\n", ""),
    ("test_each_seat_is_analog_from_its_own_bundle_and_a_downed_ranger_is_still", "(w[s] >> 16 & BR_VOICE_BITS)",
     "(w[s] & BR_VOICE_BITS)"),
    ("test_each_seat_is_analog_from_its_own_bundle_and_a_downed_ranger_is_still", "(w[s] >> 16 & 6)", "(w[s] & 6)"),
    ("test_each_seat_is_analog_from_its_own_bundle_and_a_downed_ranger_is_still", "G.down[i] = G.ana[i] = 0;",
     "G.down[i] = 0;"),
    ("test_the_game_reads_each_seats_type_and_stick_from_the_run", "PAD_TYPE[i] = i < 2 ? (G.ana[i] ? 7 : 3) : 0;",
     "PAD_TYPE[i] = i < 2 ? 3 : 0;"),
    ("test_the_game_reads_each_seats_type_and_stick_from_the_run", "        AX_X[i] = G.ax[i];\n", ""),
    ("test_the_game_reads_each_seats_type_and_stick_from_the_run", "        AX_Y[i] = G.ay[i];\n", ""),
    ("test_the_game_reads_each_seats_type_and_stick_from_the_run", "        AX_R[i] = AX_L[i] = 0;\n", ""),
    ("test_the_game_reads_each_seats_type_and_stick_from_the_run", "    pad_map();\n", ""),
    ("test_the_game_reads_each_seats_type_and_stick_from_the_run", "(G.ax[0] << 8 | G.ay[0])", "(G.ax[0] << 8 | G.ax[0])"),
    ("test_the_game_reads_each_seats_type_and_stick_from_the_run", "(G.ax[1] << 8 | G.ay[1])", "(G.ax[0] << 8 | G.ay[0])"),
    ("test_the_game_reads_each_seats_type_and_stick_from_the_run", "_pad_map:\\n  sts.l pr,@-r15\\n", "_pad_map:\\n"),
    ("test_the_game_reads_each_seats_type_and_stick_from_the_run", ".long 0x06006C2E", ".long 0x06006C26"),
    ("test_the_smooth_camera_stays_digital_for_an_analog_pad", "    {0x06024BD4, 0x6030, 0xE003},\n", ""),
    ("test_a_warp_takes_p2_along_and_moves_both_cameras", "            W32(p2 + 0x30 + 4 * i) = W32(p1 + 0x30 + 4 * i);", "            ;"),
    ("test_a_warp_takes_p2_along_and_moves_both_cameras", "        cam_shift(cam_img[1], d2);", "        ;"),
    ("test_a_warp_takes_p2_along_and_moves_both_cameras", "    {0x06016940, 0x060FB064, (unsigned long)warp_b},", ""),
    ("test_p2_joins_when_p1_has_landed", "        drop_in(1);", "        ;"),
    ("test_p2_comes_beside_p1_after_the_drop_in", "G.walk = ROUND == 0;", "G.walk = 1;"),
    ("test_p2_comes_beside_p1_after_the_drop_in", "        G.walk = 0;\n", ""),
    ("test_p2_comes_beside_p1_after_the_drop_in", "G.over = G.walk = 0;", "G.over = 0;"),
    ("test_p2_comes_beside_p1_after_the_drop_in", " - BESIDE;", ";"),
    ("test_p2_comes_beside_p1_after_the_drop_in", " && to - 0x06000000 < 0x100000", ""),
    ("test_p2_comes_beside_p1_after_the_drop_in", "#define ROUND      G8(0x14)", "#define ROUND      G8(0x15)"),
    ("test_p2_joins_when_p1_has_landed", "    *(volatile unsigned char *)(W32(me + 4) + 1) = ST_DROP;", "    ;"),
    ("test_either_seat_rescues_and_the_team_counts_it", "            br_rescue(&G.team, s);", "            br_rescue(&G.team, 0);"),
    ("test_either_seat_rescues_and_the_team_counts_it", "            P1_OBJ = P2_OBJ;", "            ;"),
    ("test_either_seat_rescues_and_the_team_counts_it", "    {0x06039308, 0x060FB064, (unsigned long)hook_rescue_entry},", ""),
    ("test_the_talking_models_clock_is_the_sessions", "    {0x06038B94, VOICE_NOW, (unsigned long)hook_voice_now},", ""),
    ("test_the_stream_cameras_clock_is_the_sessions", "    {0x06023F50, STREAM_NOW, (unsigned long)hook_voice_now},", ""),
    ("test_the_talking_models_clock_is_the_sessions", "return (long)G32(0x30C) * 0x170;", "return (long)G32(0x228) * 0x170;"),
    ("test_a_cell_outside_the_map_is_a_wall", "cmp/hs r12,r4\\n  bt 9f", "cmp/hs r4,r12\\n  bt 9f"),
    ("test_a_cell_outside_the_map_is_a_wall", "mul.l r0,r12", "nop"),
    ("test_a_cell_outside_the_map_is_a_wall", "9: mov.l 2f,r12\\n  mov #1,r0", "9: mov.l 2f,r12\\n  mov #0,r0"),
    ("test_a_movie_takes_the_sessions_pads", "    if (S.armed)\n        feed_tables();", "    if (0)\n        feed_tables();"),
    ("test_a_movie_takes_the_sessions_pads",
     "    {0x06048EB8, 0x06078004, (unsigned long)&movie_vec},", ""),
    ("test_a_movie_runs_at_most_once_a_field_and_never_waits", "    G.mfield++;\n", ""),
    ("test_a_movie_runs_at_most_once_a_field_and_never_waits", "        if (ls_ask(G.mfield))", "        ls_next();\n        if (1)"),
    ("test_a_movie_runs_at_most_once_a_field_and_never_waits", "        if (ls_ask(G.mfield))", "        if (ls_have())"),
    ("test_a_movie_runs_at_most_once_a_field_and_never_waits", "        if (ls_ask(G.mfield))", "        if (ls_ask(S.run))"),
    ("test_a_movie_runs_at_most_once_a_field_and_never_waits", "    if (G.mfield != G.mrun) {", "    if (1) {"),
    ("test_either_seat_skips_a_movie", "br_movie_word(G.edge[0], G.edge[1]);", "br_movie_word(G.edge[0], 0);"),
    ("test_either_seat_skips_a_movie", "    G.held[0] = G.edge[0] = 0;              /* the press reached one call",
     "    G.held[1] = G.edge[1] = 0;              /* the press reached one call"),
    ("test_every_console_leaves_a_movie_at_one_run", "            S.local = LS_PAD_SYNC;\n", ""),
    ("test_every_console_leaves_a_movie_at_one_run", "} while (S.seats && !br_movie_over(w0, w1));",
     "} while (0);"),
    ("test_a_movie_counts_its_frames_by_the_run", "    {0x0607812A, 0x7001, 0x7000},\n", ""),
    ("test_a_movie_counts_its_frames_by_the_run", "    feed();\n    G32(0x0C)++;\n}", "    feed();\n}"),
    ("test_the_attract_is_held_in_a_session", "    {0x06079AB2, 0x8B02, 0xA002},\n", ""),
    ("test_p2_opens_doors_and_rides_lifts", "    {0x0603B3A0, 0xD413, 0x6493},\n", ""),
    ("test_p2_opens_doors_and_rides_lifts", "    {0x0603B434, 0x0603C192, (unsigned long)box_either},", ""),
    ("test_p2_opens_doors_and_rides_lifts", "    {0x0603B298, 0x0603A92C, (unsigned long)lift_a},", ""),
    ("test_p2_opens_doors_and_rides_lifts", "3: .long 0x060FB068", "3: .long 0x060FB064"),
    ("test_p2_opens_doors_and_rides_lifts", "                W32(p1 + 0x30 + 4 * i) = W32(p2 + 0x30 + 4 * i);\n", ""),
    ("test_p2_opens_doors_and_rides_lifts", "        if (d2 < d1) {", "        if (d2 > d1) {"),
    ("test_p2_opens_doors_and_rides_lifts", "2: .long _lift_before", "2: .long _warp_before"),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "    {0x0602FD96, 0x6442, 0x402B},", ""),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "    G.vs_hit[c[2] & 0x80 ? 1 : 0] = 1;", "    G.vs_hit[0] = 1;"),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "    if (c[1] == 0x11 || c[1] == 0x12 || G8(0x49))", "    if (c[1] == 0x11)"),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "    else if (r == BR_VS_MENU)\n        scene_call(SCENE_MENU);", "    else if (r == BR_VS_MENU)\n        ;"),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "    else if (r == BR_VS_MENU)\n        scene_call(SCENE_MENU);", "    else if (r == BR_VS_MENU)\n        ls_sysres();"),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "    else if (r == BR_VS_MENU)\n        scene_call(SCENE_MENU);",
     "    else if (r == BR_VS_MENU)\n        scene_call(SCENE_MENU), ls_sysres();"),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "#define SCENE_MENU 0x12", "#define SCENE_MENU 0x01"),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "    if (!G.vs_on) {\n", "    if (!G.vs_on) {\n        W8(0x06048968) = 0; /* VS_MENU_CUR */\n"),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "G8(0x1F) != 2 || G8(0x15) != 4) {", "G8(0x15) != 4) {"),
    ("test_versus_has_no_team_rules_and_no_game_over", "    if (G.vs_on && scene == SCENE_OVER)", "    if (0)"),
    ("test_vs_mode_is_the_menus_next_row_in_a_session", "*(volatile unsigned char *)(VS_SCENES + idx) = 0x18;",
     "*(volatile unsigned char *)(VS_SCENES + idx) = 0x16;"),
    ("test_vs_mode_is_the_menus_next_row_in_a_session", "    vs_menu();\n    versus();", "    versus();"),
    ("test_vs_mode_is_the_menus_next_row_in_a_session", "    {0x0607A96A, 0xA001, 0xA00D},", ""),
    ("test_vs_mode_is_the_menus_next_row_in_a_session", "    idx = br_vs_row(*(volatile unsigned char *)d);",
     "    idx = *(volatile unsigned char *)d + 1;\n    if (idx == 2)\n        idx = 3;"),
    ("test_vs_mode_is_the_menus_next_row_in_a_session", "    if (idx < 0 || W32(VS_ART_N)", "    if (W32(VS_ART_N)"),
    ("test_vs_mode_is_the_menus_next_row_in_a_session", "        row_clear(VS_ROWS_N + 16 * idx);\n", ""),
    ("test_vs_mode_is_the_menus_next_row_in_a_session", "            dst[x] = dst[x + 0x200] = 0;",
     "            dst[x] = 0;"),
    ("test_vs_mode_is_the_menus_next_row_in_a_session",
     "row_draw((*(volatile unsigned char *)(d + 1) == idx ? VS_ROWS_N : VS_ROWS_H) + 16 * idx);",
     "row_draw(VS_ROWS_N + 16 * idx);"),
    ("test_vs_mode_is_the_menus_next_row_in_a_session",
     "    if (*(volatile unsigned char *)(d + 1) > idx)\n        *(volatile unsigned char *)(d + 1) = (unsigned char)idx;\n",
     ""),
    ("test_vs_mode_is_the_menus_next_row_in_a_session", "    if (t == G.vs_menu_task)\n        return;\n",
     "    if (t == G.vs_menu_task) {\n        G.vs_skip = 1;\n        return;\n    }\n"),
    ("test_each_console_follows_its_own_player_in_the_arena", "            cam_img[s][0] = CAM_FOLLOW;", "            ;"),
    ("test_p1_starts_on_the_arena_floor", "    {0x06028062, 0x7000, 0x6F00},", ""),
    ("test_each_camera_follows_its_own_player", "G.target ? G.target : 0;", "G.target ? G.target : s ? 4 : 0;"),
    ("test_each_arena_camera_stays_inside_the_map", "    {0x06023B24, 0x06024350, (unsigned long)cam_box_a},", ""),
    ("test_each_arena_camera_stays_inside_the_map", "    if (!G.vs_on)\n        return;\n    for (i = 0; i < 3; i++)\n        p[i]",
     "    for (i = 0; i < 3; i++)\n        p[i]"),
    ("test_each_arena_camera_stays_inside_the_map", "    br_vs_box(p, G16(0x32), G16(0x34), G16(0x36));", ""),
    ("test_each_arena_camera_stays_inside_the_map", "        W32(obj + 0x30 + 4 * i) = p[i];", "        ;"),
    ("test_each_arena_camera_stays_inside_the_map", "2: .long _vs_cam_box", "2: .long _hook_wait"),
    ("test_a_mission_end_keeps_the_hooks_low_ram", "    {0x0601E430, 0x06080000, (unsigned long)stash_out_a},\n", ""),
    ("test_a_mission_end_keeps_the_hooks_low_ram", "    {0x0601E450, 0x06080000, (unsigned long)stash_back_a},\n", ""),
    ("test_a_mission_end_keeps_the_hooks_low_ram", "    {0x0601E43C, 0xD304D205, 0xD004402B},\n", ""),
    ("test_a_mission_end_keeps_the_hooks_low_ram",      # the out's swap dropped: the hook's bytes stay overwritten
     r'"  bsr st_keep\n  nop\n  bsr st_swap\n  nop\n"                     /* the hook' + "'s back",
     r'"  bsr st_keep\n  nop\n  nop\n  nop\n"                     /* the hook' + "'s back"),
    ("test_a_mission_end_keeps_the_hooks_low_ram",      # the back's restore dropped
     r'"  bsr st_keep\n  nop\n  mov r3,r2\n  mov.l 1f,r3\n  bsr st_copy\n  nop\n"',
     r'"  bsr st_keep\n  nop\n  mov r3,r2\n  mov.l 1f,r3\n  nop\n  nop\n"'),
    ("test_a_mission_end_keeps_the_hooks_low_ram",      # the out's interrupts left on (a VBlank mid-copy runs rtc)
     r'_stash_out_a:\n"' + "\n" + r'        "  sts.l pr,@-r15\n  stc.l sr,@-r15\n  mov.l r1,@-r15\n  stc sr,r0\n  or #0xF0,r0\n',
     r'_stash_out_a:\n"' + "\n" + r'        "  sts.l pr,@-r15\n  stc.l sr,@-r15\n  mov.l r1,@-r15\n  stc sr,r0\n  or #0x00,r0\n'),
    ("test_a_mission_end_keeps_the_hooks_low_ram", r"4: .long 0x002FE000", r"4: .long 0x002FF000"),
    ("test_p2_has_its_own_area_window",
     "    {0x060185F4, 0x06018620, (unsigned long)win_first},         /* the area window's handler, its set-up's literal */\n", ""),
    ("test_p2_has_its_own_area_window", "return near_on ? near_cell[1] : 0;", "return near_on ? near_cell[0] : 0;"),
    ("test_p2_has_its_own_area_window", "    W32(0x060FB0C4) = ref;\n", ""),
    ("test_p2_has_its_own_area_window", "        W32(0x06018658 + 4 * i) = win2_last[i];\n", ""),
    ("test_p2_has_its_own_area_window", "            *(volatile unsigned char *)(0x060FD8FB + 4 * i) = 0xFF;\n", ""),
    ("test_p2_has_its_own_area_window", "    W32(0x060FB0C4) = keep;\n", ""),
    ("test_versus_counts_each_hit_and_sends_both_to_mode_select_after_the_winner",
     "    {0x0603001C, 0x060FB064, (unsigned long)hurt_hook2},", ""),
    ("test_versus_has_no_team_rules_and_no_game_over",
     "    if (G.vs_on)                            /* Versus: the arena's", "    if (0)                            /* Versus: the arena's"),
    ("test_the_hosts_save_starts_both_consoles", "    {0x060616B4, 0x06000354, (unsigned long)&hook_bup_tbl},", ""),
    ("test_the_hosts_save_starts_both_consoles", "hook_bup_tbl = LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;",
     "hook_bup_tbl = BIOS_BUP_TBL;"),
    ("test_the_hosts_save_starts_both_consoles", "#define LS_SAVE_MAX  0x740", "#define LS_SAVE_MAX  0x390"),
    ("test_every_scene_leaves_on_abc_start", "    leave_watch((G.local & BR_LEAVE) == BR_LEAVE);\n", ""),
    ("test_every_game_exit_is_a_leave_in_a_session",
     "    {0x06060B8C, 0x0600026C, (unsigned long)&exit_vec},\n", ""),
    ("test_every_game_exit_is_a_leave_in_a_session", "{\n    ls_sysres();\n}", "{\n    LS_JSR(0x0600026C);\n}"),
    ("test_the_lite_path_sets_the_320_clock_first", "0x06000320))(0)", "0x06000320))(1)"),
    ("test_the_attract_is_held_in_a_session", "            hold_attract();\n", ""),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", "#define LS_GUARD_PREP() igr_put()",
     "#define LS_GUARD_PREP() (void)0"),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard",
     "    br_igr_keep((const volatile unsigned int *)BR_IGR_STUB, igr_parts);    /* before the game's first load */\n", ""),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", "{igr_t, IGR_T}, {igr_m, IGR_M}, {igr_h,",
     "{igr_t, IGR_T}, {igr_h, IGR_M}, {igr_m,"),
    ("test_the_map_is_drawn_for_this_consoles_players_zone",
     "    {0x06034A44, 0x060FB064, (unsigned long)&zone_obj},", ""),
    ("test_the_map_is_drawn_for_this_consoles_players_zone",
     "p2 != P1_OBJ ? p2 : P1_OBJ;", "p2 != P1_OBJ ? P1_OBJ : P1_OBJ;"),
    ("test_the_map_is_drawn_for_this_consoles_players_zone", "    zone_obj = P1_OBJ;\n}", "}"),
    ("Table.test_hook_carries_bos_words_as_mkbr_does", "    {0x06024C52, 0x9001, 0xE000},",
     "    {0x06024C52, 0x9001, 0x9001},"),
    ("Table.test_hook_carries_bos_words_as_mkbr_does", "    {0x06024C60, 0x9015, 0xE000},\n", ""),
]
NO_TILT_MUTATIONS = [   # (test_br.Table case, the index of mkbr.NO_TILT's word put back to retail)
    ("test_up_and_down_never_tilt_the_smooth_camera", 0),
    ("test_up_and_down_never_tilt_the_smooth_camera", 1),
]
NEAR_MUTATIONS = (  # (test_br case, the index of mkbr.NEAR's word, None: back to retail; 0: its mov.w reads the next word)
    [("Table.test_a_vertex_near_the_camera_is_clamped_not_dropped", i, None) for i in range(14)] +
    [("Retail.test_the_near_clamp_depths", i, 0) for i in (0, 5, 7, 12)])
SOURCE_MUTATIONS += [
    ("Save.test_the_switchboard_stages_the_online_save", "#define SAVE_FROM     0x060FE000", "#define SAVE_FROM     0x060FD000"),
    ("test_the_frame_waits_tail_runs_before_the_step", "  mov.b r0,@(35,gbr)\\n", ""),
    ("test_the_frame_waits_tail_runs_before_the_step", "            step();\n        if (S.armed) {\n",
     "            ;\n        if (S.armed) {\n"),
    ("test_the_frame_waits_tail_runs_before_the_step", "#define LS_WAIT_SPIN() (G8(0x22) = 0)\n", ""),
    ("test_either_player_works_a_switch_and_a_console",
     "    {0x0603BDE0, 0x0603C192, (unsigned long)box_either},", ""),
    ("test_either_player_works_a_switch_and_a_console",
     "    {0x0603BBE8, 0x0603C192, (unsigned long)box_either},", ""),
    ("test_either_player_works_a_switch_and_a_console", "    {0x0603AD76, 0x6222, 0x6C93},\n", ""),
    ("test_either_player_works_a_switch_and_a_console", "words = s == 1 && two && con_dist(obj, p2) < 64 * 64;",
     "words = 0;"),
    ("test_either_player_works_a_switch_and_a_console", "    {0x0603B208, 0x0603B070, (unsigned long)con_entry},\n",
     ""),
    ("test_either_player_works_a_switch_and_a_console", "    swap = s != 1 && two && con_p2 == obj;", "    swap = 0;"),
    ("test_either_player_works_a_switch_and_a_console", "if (two && ((s == 1 && *st == 0) || s == 10))",
     "if (two && s == 10)"),
    ("test_either_player_works_a_switch_and_a_console", "    {0x0603AD12, 0x6222, 0x0009},", ""),
    ("test_either_player_works_a_switch_and_a_console", "con_dist(obj, p2) < con_dist(obj, p1) ? obj : 0;",
     "con_dist(obj, p2) > con_dist(obj, p1) ? obj : 0;"),
    ("test_round_13s_debris_bursts_alike_on_every_console", "{0x0607C35E, 0x7708, 0xE77F}, ", ""),
    ("test_round_13s_debris_bursts_alike_on_every_console", "            hold_debris();\n", ""),
    ("test_the_freeze_report_is_on", "#define LS_FREEZE ", "#define LS_NO_STUCK\n#define LS_FREEZE "),
    ("test_a_dead_uart_is_a_lost_call_after_120_reads", "#define LS_LSR_GONE 120 ", "#define LS_LSR_GONE 8   "),
    ("test_the_rigs_build_has_the_releases_pool_cap", '#define POOL_CAP "0x060D03E8"', '#define POOL_CAP "0x060D07E8"'),
    ("test_the_rigs_build_has_the_releases_pool_cap", '#define POOL_CAP "0x060D03E8"', '#define POOL_CAP "0x060CFBE8"'),
    ("test_the_rigs_build_has_the_releases_pool_cap", '#define HBSS_AT "0x060D0400"', '#define HBSS_AT "0x060CFC00"'),
    ("test_the_rigs_build_has_the_releases_pool_cap", "#define LS_MB     0x26001400 ", "#define LS_MB     0x260CFE00 "),
    ("Retail.test_the_hook_fits_its_home", 'unsigned int igr_h[BR_IGR_LONGS - IGR_T - IGR_M] __attribute__((section(".hbss")));',
     'unsigned int igr_h[BR_IGR_LONGS - IGR_T - IGR_M];'),
    ("test_play_costs_the_vblank_only_a_count", "  bt 3f\\n  rts\\n  nop\\n", ""),
    ("test_play_costs_the_vblank_only_a_count", "  extu.w r0,r0\\n", ""),
    ("test_play_costs_the_vblank_only_a_count", "{ unsigned short quiet; unsigned char asked; }",
     "{ unsigned char asked; unsigned short quiet; }"),
    ("test_the_boot_intro_plays_in_step_from_its_first_frame", "    if (S.seats && !S.armed) ", "    if (0) "),
    ("test_the_boot_intro_plays_in_step_from_its_first_frame", "    if (S.seats && !S.armed) ", "    if (!S.armed) "),
    ("test_the_boot_intro_plays_in_step_from_its_first_frame", "    {0x06048EB8, 0x06078004, (unsigned long)&movie_vec},", ""),
    ("test_the_seat_probe_runs_in_the_intro", "    if (!S.armed) {\n        cam_call(MOV_FRAME, 0);",
     "    if (!S.armed || G.seat < 0) {\n        cam_call(MOV_FRAME, 0);"),
]
VBL_MUTATIONS = [   # (test_br_vbl.Vbl case, old text in hook.c, new text)
    ("test_a_hung_main_loop_asks_after_12_s_and_a_wait_after_1_s", "#define VB_HUNG    720", "#define VB_HUNG    300"),
    ("test_a_hung_main_loop_asks_after_12_s_and_a_wait_after_1_s", "(vb.quiet < VB_HUNG && LS_WAITED != 2)", "vb.quiet < VB_HUNG"),
    ("test_a_hung_main_loop_asks_after_12_s_and_a_wait_after_1_s", "(vb.quiet < VB_HUNG && LS_WAITED != 2)", "0"),
    ("test_the_combo_is_seen_once_an_answer_and_every_4th_field", "        vb.asked = 0;\n", ""),
    ("test_the_combo_is_seen_once_an_answer_and_every_4th_field", "    if (vb.quiet & 3 || ", "    if ("),
    ("test_the_combo_is_seen_once_an_answer_and_every_4th_field", "    PAD_ASKED = 0;\n", ""),
    ("test_only_all_four_buttons_on_a_pad_are_the_leave", "LS_LEAVE_RAW(o[2], o[4])", "(o[2] & 0x0F) != 0x0F"),
    ("test_only_all_four_buttons_on_a_pad_are_the_leave", "LS_LEAVE_RAW(o[2], o[4])", "!(o[2] & 0x07)"),
    ("test_no_pad_or_another_device_is_never_the_leave", "(id == 0xF1 || id == 0x16) && *o < 0x20 && ", "*o < 0x20 && "),
    ("test_no_pad_or_another_device_is_never_the_leave", "*o < 0x20 && ", ""),
    ("test_a_multitaps_first_pad_is_read_and_its_empty_sockets_skipped", "--i && *o == 0xFF", "0"),
    ("test_a_multitaps_first_pad_is_read_and_its_empty_sockets_skipped", "id == 0x16", "0"),
    ("test_a_running_command_or_a_clock_read_is_left_alone", " || SMPC[SMPC_SF] & 1)", ")"),
    ("test_a_running_command_or_a_clock_read_is_left_alone", "PAD_CLOCK[0] | PAD_CLOCK[1]", "PAD_CLOCK[0]"),
    ("test_a_running_command_or_a_clock_read_is_left_alone", "PAD_CLOCK[0] | PAD_CLOCK[1]", "PAD_CLOCK[1]"),
    ("test_more_data_waiting_is_dropped_before_the_next_ask", "    if (SMPC[SMPC_SR] & 0x20)\n", ""),
    ("test_more_data_waiting_is_dropped_before_the_next_ask", "        SMPC_IREG0 = 0x40; ", "        ; "),
]

LD_MUTATIONS = [   # (test_br.Source case, old text in hook.ld, new text)
    ("test_the_rigs_build_has_the_releases_pool_cap", ".mbox 0x06001400 ", ".mbox 0x060CFE00 "),
    ("test_a_mission_end_keeps_the_hooks_low_ram", "_keep = .; *(.rodata.sess16)",
     "*(.rodata.sess16) _keep = .;"),
    ("test_a_mission_end_keeps_the_hooks_low_ram", "_stash = .; . += _cold_end - _keep;",
     "_stash = .; . += _cold_end - _keep - 64;"),
    ("test_a_mission_end_keeps_the_hooks_low_ram", ".hole 0x060EF0B0 ", ".hole 0x060EE970 "),
    ("test_a_mission_end_keeps_the_hooks_low_ram", "ASSERT(_hole_end <= 0x060F0000,", "ASSERT(_hole_end <= 0x060F1000,"),
    ("test_a_mission_end_keeps_the_hooks_low_ram", "*(.boot) . = ALIGN(4); *(.rodata.bo) *(.rodata.lits) }",
     "*(.boot) . = ALIGN(4); *(.rodata.bo) }"),
    ("test_a_mission_end_keeps_the_hooks_low_ram", "_slow = .; *(.rodata.touch16) . = ALIGN(4); _keep = .;",
     "_slow = .; _keep = .; *(.rodata.touch16) . = ALIGN(4);"),
    ("test_fire_explosions_and_enemies_hurt_the_player_they_touch", "_slow = .; *(.rodata.touch16) . = ALIGN(4);",
     "_slow = .;"),
    ("test_fire_explosions_and_enemies_hurt_the_player_they_touch", "*(.text.team) *(.text.hurt_touch)", "*(.text.team)"),
    ("test_a_leave_puts_aethers_stub_back_for_the_guard", ".igrm 0x060D3600 (NOLOAD)", ".igrm 0x060D3400 (NOLOAD)"),
]
LSNET_MUTATIONS = [   # (test_br.Source case, old text in common/lsnet.h, new text)
    ("test_a_leave_puts_aethers_stub_back_for_the_guard",
     "#ifdef LS_GUARD_PREP\n        LS_GUARD_PREP();", "#ifdef LS_GUARD_PREP\n        ;"),
    ("test_the_frame_waits_tail_runs_before_the_step", "#ifdef LS_WAIT_SPIN\n        LS_WAIT_SPIN();\n#endif\n", ""),
]
IGR_MUTATIONS = [   # (test_br_igr.Igr case, old text in br_igr.h, new text)
    ("test_a_damaged_copy_is_never_put_back", "    if (s != BR_IGR_SEAL)\n        return 0;\n", ""),
    ("test_a_kept_stub_is_put_back_over_the_loaders_data", "pt[k].p[i] = *home++;", "pt[k].p[i] = *home;"),
    ("test_the_parts_go_back_in_order_whatever_their_sizes", "            *home++ = pt[k].p[i];",
     "            *home++ = pt[0].p[i];"),
    ("test_no_copy_kept_puts_nothing_back", "    unsigned int i, k, s = 0;", "    unsigned int i, k, s = BR_IGR_SEAL;"),
]
SAVE_MUTATIONS = [   # (test_br.Save case, "mkonline": old text in tools/mkonline.py, new | "mkbr": attribute, value)
    ("test_the_switchboard_stages_the_online_save", "mkonline", '"BRANGERS_ON:060FE000:740"', '"B_RANGERS__:060FE000:740"'),
    ("test_the_switchboard_stages_the_online_save", "mkonline", '"BRANGERS_ON:060FE000:740"', '"BRANGERS_ON:060FD000:740"'),
    ("test_the_switchboard_stages_the_online_save", "mkonline", '"BRANGERS_ON:060FE000:740"', '"BRANGERS_ON:060FE000:76C"'),
    ("test_the_online_save_has_its_own_name", "mkbr", "SAVE_NAME", b"B_RANGERS__"),
    ("test_the_online_save_has_its_own_name", "mkbr", "SAVE_NAME", b""),
    ("test_the_online_save_has_its_own_name", "mkbr", "SAVE_NAME_AT", 0x060560EE),
]


def logic_survivors():
    """prove_fail_logic.py's mutations of br_logic.h against test_br_logic (in a copy of the folder)."""
    out = []
    for old, new in ([("", "")] if LOGIC_MUTANTS else []) + LOGIC_MUTANTS:
        d = Path(tempfile.mkdtemp())
        for f in ("host_test.c", "test_br_logic.py"):
            shutil.copy(HERE / f, d / f)
        src = (HERE / "br_logic.h").read_text()
        assert not old or src.count(old) == 1, old
        (d / "br_logic.h").write_text(src.replace(old, new) if old else src)
        r = subprocess.run([sys.executable, "-m", "unittest", "test_br_logic"], cwd=d, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
        if not old:                             # tests that fail by themselves would catch every mutation
            if r.returncode:
                sys.exit("test_br_logic fails on the unchanged copy:\n" + r.stdout)
        elif r.returncode == 0:
            out.append(("logic", old, new))
    return out


def unchanged_first():
    """Every test a mutation names passes (or skips itself) with nothing changed, or the script stops."""
    src = lambda n: "test_br." + (n if "." in n else "Source." + n)     # noqa: E731
    names = (["test_br.Pad." + m[0] for m in PAD_MUTATIONS] + [src(m[0]) for m in SOURCE_MUTATIONS] +
             ["test_br_vbl.Vbl." + m[0] for m in VBL_MUTATIONS] + ["test_br.Table." + m[0] for m in NO_TILT_MUTATIONS] +
             ["test_br." + m[0] for m in NEAR_MUTATIONS] +
             ["test_br.Source." + m[0] for m in LD_MUTATIONS + LSNET_MUTATIONS] +
             ["test_br_igr.Igr." + m[0] for m in IGR_MUTATIONS] + ["test_br.Save." + m[0] for m in SAVE_MUTATIONS])
    out = io.StringIO()
    tests = unittest.TestLoader().loadTestsFromNames(list(dict.fromkeys(names)))
    r = unittest.TextTestRunner(stream=out, verbosity=0).run(tests)
    if not r.wasSuccessful():
        sys.exit("the tests the mutations name fail on the unchanged source:\n" + out.getvalue())


def only(muts):
    """PROVE_ONLY=a,b: only the mutations whose test name holds one of these."""
    keys = [k for k in os.environ.get("PROVE_ONLY", "").split(",") if k]
    return [m for m in muts if not keys or any(k in m[0] for k in keys)]


def main():
    global PAD_MUTATIONS, SOURCE_MUTATIONS, NO_TILT_MUTATIONS, LD_MUTATIONS, LOGIC_MUTANTS, NEAR_MUTATIONS
    if os.environ.get("PROVE_ONLY"):
        PAD_MUTATIONS, SOURCE_MUTATIONS, NEAR_MUTATIONS = only(PAD_MUTATIONS), only(SOURCE_MUTATIONS), only(NEAR_MUTATIONS)
        NO_TILT_MUTATIONS, LD_MUTATIONS, LOGIC_MUTANTS = only(NO_TILT_MUTATIONS), only(LD_MUTATIONS), []
    survived, not_run = [], []
    unchanged_first()

    def note(r, item):
        """A test that skipped itself (no BR_CUE: the Retail class) proves nothing: not run, not survived."""
        if r.testsRun and len(r.skipped) == r.testsRun:
            not_run.append((item, r.skipped[0][1]))
        elif r.wasSuccessful():
            survived.append(item)

    loader = unittest.TestLoader()
    null = open(os.devnull, "w")
    pad = (HERE / P).read_text()
    for name, old, new in PAD_MUTATIONS:
        assert pad.count(old) == 1, (name, old)
        t.PAD_SRC = pad.replace(old, new)
        r = unittest.TextTestRunner(stream=null, verbosity=0).run(loader.loadTestsFromName("test_br.Pad." + name))
        note(r, (name, old, new))
    t.PAD_SRC = None
    base = (HERE / "hook.c").read_text().replace("\r\n", "\n")
    for name, old, new in SOURCE_MUTATIONS:
        assert base.count(old) == 1, (name, old)
        t.HOOK_SRC = base.replace(old, new)
        case = "test_br." + (name if "." in name else "Source." + name)
        r = unittest.TextTestRunner(stream=null, verbosity=0).run(loader.loadTestsFromName(case))
        note(r, (name, old, new))
    t.HOOK_SRC = None
    import test_br_vbl as tv
    for name, old, new in VBL_MUTATIONS if not os.environ.get("PROVE_ONLY") else only(VBL_MUTATIONS):
        assert base.count(old) == 1, (name, old)
        tv.HOOK_SRC = base.replace(old, new)
        r = unittest.TextTestRunner(stream=null, verbosity=0).run(loader.loadTestsFromName("test_br_vbl.Vbl." + name))
        note(r, (name, old, new))
    tv.HOOK_SRC = None
    no_tilt = t.mkbr.NO_TILT
    for name, i in NO_TILT_MUTATIONS:
        t.mkbr.NO_TILT = tuple((a, s, s if k == i else w) for k, (a, s, w) in enumerate(no_tilt))
        r = unittest.TextTestRunner(stream=null, verbosity=0).run(loader.loadTestsFromName("test_br.Table." + name))
        note(r, (name, "NO_TILT", i))
    t.mkbr.NO_TILT = no_tilt
    near = t.mkbr.NEAR
    for name, i, word in NEAR_MUTATIONS:
        if word is None:            # put back to retail
            t.mkbr.NEAR = tuple((a, s, s if k == i else w) for k, (a, s, w) in enumerate(near))
        else:                       # the mov.w reads the word after the next instruction, not the depth
            t.mkbr.NEAR = tuple((a, s, w & 0xFF00 if k == i else w) for k, (a, s, w) in enumerate(near))
        r = unittest.TextTestRunner(stream=null, verbosity=0).run(loader.loadTestsFromName("test_br." + name))
        note(r, (name, "NEAR", i, word))
    t.mkbr.NEAR = near
    ld = (HERE / "hook.ld").read_text().replace("\r\n", "\n")
    for name, old, new in LD_MUTATIONS:
        assert ld.count(old) == 1, (name, old)
        t.LD_SRC = ld.replace(old, new)
        r = unittest.TextTestRunner(stream=null, verbosity=0).run(loader.loadTestsFromName("test_br.Source." + name))
        note(r, (name, old, new))
    t.LD_SRC = None
    lsn = (HERE.parent / "common" / "lsnet.h").read_text().replace("\r\n", "\n")
    for name, old, new in LSNET_MUTATIONS:
        assert lsn.count(old) == 1, (name, old)
        t.LSNET_SRC = lsn.replace(old, new)
        r = unittest.TextTestRunner(stream=null, verbosity=0).run(loader.loadTestsFromName("test_br.Source." + name))
        note(r, (name, old, new))
    t.LSNET_SRC = None
    import test_br_igr as ti
    igr = (HERE / "br_igr.h").read_text().replace("\r\n", "\n")
    for name, old, new in IGR_MUTATIONS:
        assert igr.count(old) == 1, (name, old)
        ti.SRC = igr.replace(old, new)
        r = unittest.TextTestRunner(stream=null, verbosity=0).run(loader.loadTestsFromName("test_br_igr.Igr." + name))
        note(r, (name, old, new))
    ti.SRC = None
    mk = (HERE.parent.parent / "tools" / "mkonline.py").read_text().replace("\r\n", "\n")
    for name, kind, old, new in SAVE_MUTATIONS:
        if kind == "mkonline":
            assert mk.count(old) == 1, (name, old)
            t.MKONLINE_SRC = mk.replace(old, new)
        else:
            keep = getattr(t.mkbr, old)
            setattr(t.mkbr, old, new)
        r = unittest.TextTestRunner(stream=null, verbosity=0).run(loader.loadTestsFromName("test_br.Save." + name))
        if kind == "mkonline":
            t.MKONLINE_SRC = None
        else:
            setattr(t.mkbr, old, keep)
        note(r, (name, old, new))
    survived += logic_survivors()
    n = (len(PAD_MUTATIONS) + len(SOURCE_MUTATIONS) + len(NO_TILT_MUTATIONS) + len(LD_MUTATIONS) + len(LOGIC_MUTANTS) +
         len(LSNET_MUTATIONS) + len(IGR_MUTATIONS) + len(NEAR_MUTATIONS) + len(SAVE_MUTATIONS))
    print("%d mutations, %d survived, %d not run" % (n, len(survived), len(not_run)))
    for s in survived:
        print("  survived:", s)
    for s, why in not_run:
        print("  not run (%s):" % why, s)
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
