/* Burning Rangers (USA) MK-81803 V1.001: co-op on two Saturns, one player each, every console simulating both
 * players' cameras and showing its own (NOTES.md). Bo Bayles' co-op patch and smooth camera are re-applied here as
 * stock-checked words. The lockstep transport is patches/common/lsnet.h. */

#define GBR        0x060FFC00
#define G8(o)      (*(volatile unsigned char *)(GBR + (o)))
#define G16(o)     (*(volatile unsigned short *)(GBR + (o)))
#define G32(o)     (*(volatile unsigned long *)(GBR + (o)))
#define W16(a)     (*(volatile unsigned short *)(a))
#define W32(a)     (*(volatile unsigned long *)(a))
#define GAME_ENTRY 0x06004000                       /* 0.BIN's entry: the IP's own last jsr */
#define GAME_SIZE  429216                           /* 0.BIN as retail: the resident hook follows it in the file */
#define SCUIM      (*(void (**)(long, long))0x06000340)
#define PARSE      0x060071CC                       /* the SMPC parser the pad step calls (literal 0x06006C5C) */
#define CAM        0x06023A6C                       /* the camera object's handler (literal 0x0602390C) */
#define PLAYER     0x0602A288                       /* a player object's update (its handler, literals 0x06029F68, 0x0602AA44) */
#define VOICE_STAT 0x06060338                       /* the CD stream's status (r4 = the handle): 0 or 5 = ended */
#define VOICE      W32(0x0605BEB4)                  /* the voice stream's handle (0x0604BD14 starts a line) */
#define VOICE_POS  0x0604BE0C                       /* "has the line passed r4?" (1 literal, 0x0601D63C: the navigator's
                                                       next line) */
#define VOICE_NOW  0x0604BEE0                       /* the voice stream's play position (1 literal, 0x06038B94: a talking
                                                       model's keys, 0x06038B38) */
#define STREAM_NOW 0x0604BEA6                       /* the CD stream 0x0605BEB0's play position (1 literal, 0x06023F50: the
                                                       stream camera 0x06023F08's cue walk) */
#define VOICE_DONE 0x0604BDE2                       /* "has the voice line ended?" (22 literals over 0.BIN, PRGTTL, MAIL, MOV, PRG41) */
#define RNG_STATE  W32(0x06023720)                  /* x = 5x + 0x3537 (0x06024334) */
#define POOL_BUCKETS 0x060CB700                     /* the map's polygon pool: 64 depth buckets, then 0x18-byte entries */
                                                    /* from 0x060CB800, bumped per frame with no bound of its own: POOL_CAP */
#define RNG2       0x060FFEE4                       /* the second generator (0x06008A96, 53 literals): state, step */
#define RNG3       W32(0x0604A340)                  /* the third (0x0604A2D0, 0x0604A300), seeded from RNG2 per round */
#define RTC        ((volatile unsigned char *)0x0605BD30)   /* the parser's copy of SMPC's clock (0x06007200): RNG2's
                                                               and RNG3's seed (0x0601CC92, 0x0604A32C) */
#define P1_OBJ     W32(0x060FB064)                  /* the player objects (camera table slots 0 and 4) */
#define P2_OBJ     W32(0x060FB068)
#define CAM_OBJ    W32(0x060FB09C)                  /* the main camera object */
#define PAD_TYPE   ((volatile unsigned char *)0x060FF090)   /* the parser's 12 connectors: 3 digital, 7 analog */
#define PAD_HELD   ((volatile unsigned short *)0x060FEF92)
#define PAD_EDGE   ((volatile unsigned short *)0x060FEFAA)
#define AX_X       ((volatile unsigned char *)0x060FF052)   /* the parser's analog tables by connector (a 7's id 0x16: */
#define AX_Y       ((volatile unsigned char *)0x060FF05E)   /* 0x060074F0); the pad step copies a 7's into its record's */
#define AX_R       ((volatile unsigned char *)0x060FF076)   /* +10 to +13 (0x06006CF8) */
#define AX_L       ((volatile unsigned char *)0x060FF082)
#define BR_NO_PARSE 0xFF                            /* PAD_TYPE[0] before the parser: left there, it parsed no pads */
#define REC_P1     0x060F8442                       /* each player's pad record (type, analog) */
#define REC_P2     0x060F8422
#define OVL        ((volatile unsigned long *)0x06078000)   /* the loaded overlay's entry table */
#define BR_DRAIN_RUNS 64                            /* the helper's largest input delay (sbhelper EDGE_DELAY_MAX 60) + 4 */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)   /* [0] session seed, [1] START seed 4C53 <seats> 02 */
#define SCENE_MOV1 0x0F
#define SCENE_MOV2 0x10
#define SCENE_PLAY 0x07
#define NEAR_A     0x06019A4C                       /* "is the object r1 near the camera?" */
#define NEAR_B     0x06019A52                       /* ... the point r4-r6 */
#define LOS_CAM    0x0603D4B4                       /* "can the camera see the object r1?" */
#define PIT_FALL   0x0601DE04                       /* P1's fall: hurt, then a pit's game over (literal 0x0601DDF4) */
#define PIT_BOX    0x0603D1D4                       /* a pit object's handler: P1 in its box, game over (0x060196DC) */
#define SCENE_SET  0x0601E246                       /* the scene change (r7 = the scene; 15 callers) */
#define SCENE_OVER 0x0B                             /* game over: a hit with no crystals (0x0602FF2C) */
#define SCENE_MENU 0x12                             /* back to MODE SELECT: PRGTTL's entry 5 (0x06079CD0: FFC1F = 0, scene
                                                       1, the menu's task), MAIL's EXIT's and every row's return scene */
#define CRYSTALS(p) W16((p) + 0x18)                 /* a player's stats block: crystals */
#define STATS_P1   0x060FFE50
#define STATS_P2   0x060FFE80                       /* P2's for a hit (0x0602FF48) */
#define STATS_P2V  0x060FFE78                       /* P2's for a pickup in two-player mode: the touching player's
                                                       block, 0x28 apart (0x0603C902, the crystal's +0x1E) */
#define STATE(p)   ((p) >= 0x06000000 && (p) < 0x06100000 ? *(volatile unsigned char *)(W32((p) + 4) + 1) : 0)
#define ST_WAIT    BR_ST_WAIT                       /* a player's update state: waiting for the round's intro */
#define ST_DROP    0x0B                             /* ... the drop-in (then 0x0C, 0x0D: the landing; 0x00: play) */

#define BR_STEPS_PER_S 20

#define MOV_FRAME  0x06078120                       /* MOV.BIN's frame (scene 0x10; its entry table's second word) */
#define MOV_FC_ADD 0x0607812A                       /* ... its add #1 to the frame count GBR+0x0C, once per call */

#define LS_SEATS 2
#define LS_MOVIE
#define LS_PADW  4
#define LS_DROP_RESETS              /* a lost call goes back to the room */
#define LS_LSR_GONE 120             /* a UART that reads 0xFF this often in a row: the call is lost (under 0.5 ms of a wait) */
#define LS_STUCK_ATTR __attribute__((section(".hbss2")))
#define LS_FREEZE                   /* hook_vbl asks whether the main loop is in ls_wait */
#define LS_SENDS_SYNC               /* a console whose movie is over steps on with LS_PAD_SYNC until every seat's is */
/* The Lite path's reboot: the game runs at the 352 clock (NOTES.md, Gate 1), so the 320 clock first, as Aether's
   launcher does on its return (menu/launcher/lmain.c: SYS_CHGSYSCK(0); its entry is *0x06000320, relaunch.h). */
#define LS_LITE_PREP() ((void (*)(long))(*(volatile unsigned long *)0x06000320))(0)
/* Aether's path: its stub home put back for the guard (br_igr.h; the game's loads overwrite it) */
void igr_put(void);
#define LS_GUARD_PREP() igr_put()
/* While a step waits: VBlank-In's field count GBR+0x22 under 40 (its forced flip for a slow frame) */
#define LS_WAIT_SPIN() (G8(0x22) = 0)
#ifdef HARNESS
#define LS_MB     0x26001400        /* rig/lsharness.py's mailbox: in the BIOS's work area (hook.ld .mbox) */
unsigned char ls_rig_mb[0x180] __attribute__((section(".mbox"), used));     /* hook.ld (its last byte used: 0x17B) */
#define LS_PADLOG
#endif
/* lsnet's S above the polygon pool's cap with Aether's stub part (hook.ld .hbss; hook_boot zeroes it): the home is
   full (NOTES.md, The pool cap) */
#define LS_S_ATTR __attribute__((section(".hbss")))
#include "lsnet.h"
#include "br_logic.h"
#include "br_pad.h"
#include "br_vs.h"
#include "br_igr.h"

/* The stub home's copy (br_igr.h), 0x152 longs in three parts: the free end of the tail (0.BIN's load puts zeros
   there), the 512 B margin under the object pool (hook.ld .igrm) and the rest in the home's bss. */
#define IGR_T 108
#define IGR_M 128
unsigned int igr_t[IGR_T] __attribute__((section(".igrt")));
unsigned int igr_m[IGR_M] __attribute__((section(".igrm")));
/* above the polygon pool's cap (hook.ld .hbss: 0x060D0400) */
unsigned int igr_h[BR_IGR_LONGS - IGR_T - IGR_M] __attribute__((section(".hbss")));
static const br_igr_part igr_parts[BR_IGR_PARTS] __attribute__((section(".igrp"), used)) = {
    {igr_t, IGR_T}, {igr_m, IGR_M}, {igr_h, BR_IGR_LONGS - IGR_T - IGR_M}};

/* ls_sysres's LS_GUARD_PREP: right before its jump to Aether's guard */
__attribute__((noinline)) void igr_put(void)
{
    (void)br_igr_put((volatile unsigned int *)BR_IGR_STUB, igr_parts);
}

#define CALL(a)(*(void (*volatile)(void))(a))     /* D24: never a constant function pointer */
static long (*volatile voice_stat)(long) = (long (*)(long))VOICE_STAT;
static long (*volatile voice_pos)(long) = (long (*)(long))VOICE_POS;
static long (*volatile voice_now)(void) = (long (*)(void))VOICE_NOW;

/* ---- the patch table: every word checked against retail before any is written (hook_boot) ---- */

typedef struct { unsigned long addr; unsigned short stock, word; } patch16;
typedef struct { unsigned long addr, stock, word; } patch32;

/* Bo Bayles' co-op patch (32bits.substack.com/p/burning-rangers-co-op-mod) and smooth camera
   (32bits.substack.com/p/nights-camera-action; privateye tested it), as he published them. */
static const patch16 bo[] = {
    {0x06004166, 0x0200, 0x0202},   /* default debug word: PLAYER-2 */
    {0x06029B54, 0xE003, 0xE000},   /* the partner's control mode: player, not AI */
    {0x0601C8EA, 0x880E, 0x8803},   /* round advance: training (03) -> Mission 1 (00), M2 outro (0E) -> 0A */
    {0x0601C8EC, 0x8B06, 0x8B01},
    {0x0601C8EE, 0xC41F, 0xE000},
    {0x0601C8F0, 0x8804, 0xC015},
    {0x0601C8F2, 0x8B03, 0x880E},
    {0x0601C8F4, 0xE000, 0x8B02},
    {0x0601C8F6, 0xC000, 0xE00A},
    {0x0601C8F8, 0x000B, 0xC015},
    {0x0601D170, 0x0003, 0x0303},   /* P2's character per mission */
    {0x0601D172, 0x00FC, 0x03FC},
    {0x0601D174, 0xFC00, 0xFCFF},
    {0x0601D178, 0x0000, 0xFFFF},
    {0x0601D17A, 0x0200, 0x0202},
    {0x0601D17C, 0x0000, 0x0200},
    {0x0601D17E, 0xFC00, 0xFCFF},
    {0x0601D180, 0x0000, 0xFFFF},
    {0x0601D182, 0xFD00, 0xFFFF},
    {0x0603B018, 0xC41F, 0xE004},   /* Mission 1 cutscene: P2 keeps control */
    {0x0601F998, 0xC41F, 0xE004},   /* Mission 2 cutscene */
    {0x060162E8, 0x0B40, 0x0641},   /* Mission 3 door teleport */
    {0x060162EC, 0x02C0, 0x02BA},
    {0x060162F0, 0x0700, 0x08A0},
    {0x0601DE9C, 0xC02D, 0x0009},   /* Mission 4 NPC logic */
    {0x060166FE, 0x400B, 0x0009},
    {0x0601E5BC, 0xC531, 0xC530},   /* P2 to P1 on A held, not pressed */
    {0x06024A4A, 0xC443, 0xE001},   /* smooth camera */
    {0x06024BC8, 0xC45C, 0xE002},
    {0x06024BD4, 0x6030, 0xE003},
    {0x06024C82, 0xC52E, 0xC45C},
    {0x06024C84, 0xC804, 0xC810},
    {0x06024CB0, 0x2000, 0x4000},
    {0x06024C90, 0xE000, 0xC000},
    {0x06024C52, 0x9001, 0xE000},   /* not Bo's: Up/Down never set the smooth camera's pitch target (mkbr NO_TILT) */
    {0x06024C60, 0x9015, 0xE000},
    /* not Bo's: a map vertex near or behind the camera takes the clamp depth instead of dropping its faces (the black
       floor and wall flashes; mkbr NEAR: the 32-bit-matrix transforms only), its model draw gives it every clip bit */
    /* master, 32-bit matrix (0x06013C78; model draw 0x06013EC0) */
    {0x06013CBA, 0xE520, 0x95FF},
    {0x06013CE8, 0x4528, 0x3653},
    {0x06013CEA, 0x3653, 0x0E8F},
    {0x06013CEC, 0x0E8F, 0x8900},
    {0x06013CEE, 0x8B09, 0x6653},
    {0x06013F34, 0xC6C1, 0x9082},
    {0x06013F38, 0x3103, 0x3013},
    /* slave draw job, 32-bit (0x06014750; 0x0601480A) */
    {0x06014790, 0xE520, 0x95CF},
    {0x060147BE, 0x4528, 0x3653},
    {0x060147C0, 0x3653, 0x0E8F},
    {0x060147C2, 0x0E8F, 0x8900},
    {0x060147C4, 0x8B0C, 0x6653},
    {0x0601489C, 0xC6C1, 0x9049},
    {0x060148A0, 0x3103, 0x3013},
    {0x06028062, 0x7000, 0x6F00},   /* Versus: P1's arena spawn y above the floor (Bo's hacking guide) */
    /* "has the voice line ended?" 0x0604BDE2: jump to hook_voice through the literal below */
    {0x0604BDE2, 0x4F22, 0xD001},
    {0x0604BDE4, 0xD24F, 0x402B},
    {0x0604BDE6, 0xD35D, 0x0009},
    /* the map's polygon pool (0x06037690's two bump sites): jump to a capped copy through the bucket literal */
    {0x06037872, 0x6039, 0x482B},
    {0x06037874, 0x4009, 0x0009},
    {0x060379B8, 0x6039, 0x482B},
    {0x060379BA, 0x4009, 0x0009},
    /* the area window's reference 0x060185F8: jump to hook_ref through the literal below */
    {0x060185F8, 0xD406, 0xD001},
    {0x060185FA, 0xC42D, 0x402B},
    {0x060185FC, 0xE801, 0x0009},
    /* the map's cell query 0x0603D468: jump to cell_q through the literal below (its own dead words) */
    {0x0603D468, 0xDC18, 0xD001},
    {0x0603D46A, 0x6CC2, 0x402B},
    {0x0603D46C, 0xC519, 0x0009},
    /* the survivors' rescue test 0x06039274 (P1 only): jump to hook_rescue_entry through its own literal 0x06039308 */
    {0x06039274, 0x4F22, 0xD024},
    {0x06039276, 0xD224, 0x402B},
    {0x06039278, 0x6222, 0x0009},
    /* the area warps 0x06016846 (P1 by an offset) and 0x060168F4 (P1 to a point): jump to warp_a/warp_b through their
       own P1 literals (each its function's first word's only) */
    {0x06016846, 0xD214, 0xD014},
    {0x06016848, 0x6222, 0x402B},
    {0x0601684A, 0xD314, 0x0009},
    {0x060168F4, 0xD212, 0xD012},
    {0x060168F6, 0x6222, 0x402B},
    {0x060168F8, 0xD312, 0x0009},
    /* a door's open test 0x0603B376: the touch test (both players) leaves the touching player's object in r9, and
       its facing check then read P1's (*0x060FB064) heading: it reads the touching player's (P2 opens doors) */
    {0x0603B3A0, 0xD413, 0x6493},
    {0x0603B3A2, 0x6442, 0x0009},
    /* a console's state 1 (0x0603AD48): the touch test (both players) leaves the toucher's object in r9; its facing
       and state tests then read P1's object (*0x060FB064): they read the toucher's (kept in r12 over the atan2
       0x06008B1C, which writes r9); its B test reads GBR+0x5E, the toucher's in a session (hook_con) */
    {0x0603AD10, 0xD207, 0x6293},   /* state 0: the toucher's "at a console" byte +14 (its B is the console's) */
    {0x0603AD12, 0x6222, 0x0009},
    {0x0603AD74, 0xD21F, 0x6293},
    {0x0603AD76, 0x6222, 0x6C93},
    {0x0603ADAC, 0xD411, 0x64C3},
    {0x0603ADAE, 0x6442, 0x0009},
    /* the frame wait 0x060068A4: push r0 (stock), then jump to hook_wait_entry through the literal below */
    {0x060068A6, 0x4F22, 0xD001},
    {0x060068A8, 0x2F76, 0x402B},
    {0x060068AA, 0x2F66, 0x0009},
};
#define NBO (sizeof bo / sizeof bo[0])

extern void box_either(void), lift_a(void), hurt_hook(void), hurt_hook2(void), con_entry(void);
extern unsigned long hook_bup_tbl;
extern const unsigned long hook_bup_init_ptr;
extern void hook_wait_entry(void), hook_cam_entry(void), hook_player_entry(void), hook_vbl_entry(void), pool_a(void),
    pool_b(void), warp_a(void), warp_b(void), hook_death_entry(void), hook_fall_entry(void), hook_box_entry(void), hook_rescue_entry(void), near_a(void), near_b(void), los_a(void), hook_ref(void), win_first(void),
    cell_q(void), cam_box_a(void), stash_out_a(void), stash_back_a(void), hurt_touch(void);
long hook_parse(void), hook_voice(void), hook_voice_pos(long at), hook_voice_now(void);

void hook_movie(void);
unsigned long movie_vec = (unsigned long)hook_movie;           /* scene 0x10's stub jumps through this word */
static const patch32 lits[] = {
    {0x060068AC, 0x2F562F46, (unsigned long)hook_wait_entry},  /* the trampoline's literal (stock: two pushes) */
    {0x06006C5C, PARSE, (unsigned long)hook_parse},             /* the pad step's parser call */
    {0x06018600, 0x8903C443, (unsigned long)hook_ref},          /* the area reference's trampoline literal */
    {0x060185F4, 0x06018620, (unsigned long)win_first},         /* the area window's handler, its set-up's literal */
    {0x0603D470, 0xC51B20DE, (unsigned long)cell_q},            /* the cell query's trampoline literal */
    {0x0604BDE8, 0x430B6422, (unsigned long)hook_voice},        /* the voice poll's literal (stock: jsr @r3, mov.l) */
    {0x0601D63C, VOICE_POS, (unsigned long)hook_voice_pos},     /* the navigator's position poll (its sole call) */
    {0x06038B94, VOICE_NOW, (unsigned long)hook_voice_now},     /* the talking model's position read (its sole call) */
    {0x06048EB8, 0x06078004, (unsigned long)&movie_vec},       /* scene 0x10's stub 0x06048EB0: its sole literal (the
                                                                   movie's frame is MOV.BIN's entry word 0x06078004) */
    {0x0602390C, CAM, (unsigned long)hook_cam_entry},           /* the camera object's handler, set at its creation */
    {0x06029F68, PLAYER, (unsigned long)hook_player_entry},     /* a player's update, set at its creation */
    {0x0602AA44, PLAYER, (unsigned long)hook_player_entry},     /* ... and when it returns to it */
    {0x0602FF4C, SCENE_SET, (unsigned long)hook_death_entry},
    {0x0601DE80, SCENE_SET, (unsigned long)hook_death_entry},  /* a fall's game over (0x0601DE4C) */
    {0x0603D2AC, SCENE_SET, (unsigned long)hook_death_entry},  /* a pit box's game over (0x0603D290) */
    {0x0601DDF4, PIT_FALL, (unsigned long)hook_fall_entry},     /* the fall test (the mission frame's sole call) */
    {0x06016898, 0x060FB064, (unsigned long)warp_a},            /* the warps' trampoline literals */
    {0x06016940, 0x060FB064, (unsigned long)warp_b},
    {0x06039308, 0x060FB064, (unsigned long)hook_rescue_entry}, /* the rescue test's (its sole loader 0x06039276) */
    {0x060196DC, PIT_BOX, (unsigned long)hook_box_entry},       /* the pit box's handler (its type's entry) */
    {0x06038A00, NEAR_A, (unsigned long)near_a},                /* "near the camera?" (every literal of each entry) */
    {0x060390C0, NEAR_A, (unsigned long)near_a},
    {0x0603A048, NEAR_A, (unsigned long)near_a},
    {0x0603B6AC, NEAR_A, (unsigned long)near_a},
    {0x0603BFDC, NEAR_A, (unsigned long)near_a},
    {0x0603C064, NEAR_A, (unsigned long)near_a},
    {0x06039FEC, NEAR_B, (unsigned long)near_b},
    {0x06038A44, LOS_CAM, (unsigned long)los_a},                /* "can the camera see it?" (every literal) */
    {0x060390A4, LOS_CAM, (unsigned long)los_a},
    {0x06039128, LOS_CAM, (unsigned long)los_a},
    {0x0603ACBC, LOS_CAM, (unsigned long)los_a},  /* the hit with no crystals: game over (sole loader) */
    {0x0603B434, 0x0603C192, (unsigned long)box_either},       /* a door's box test of P1 (its second kind) */
    {0x0603BDE0, 0x0603C192, (unsigned long)box_either},       /* a shutter's switch (row 3, 0x0603BD80) */
    {0x0603BBE8, 0x0603C192, (unsigned long)box_either},       /* ... and its hold open (0x0603BB60) */
    {0x0603B1E4, 0x0603AD34, (unsigned long)con_entry},        /* a console's states 1, 2, 3, 10 (its table */
    {0x0603B1E8, 0x0603AF34, (unsigned long)con_entry},        /* 0x0603B1E0 by obj+1): hook_con */
    {0x0603B1EC, 0x0603B17C, (unsigned long)con_entry},
    {0x0603B208, 0x0603B070, (unsigned long)con_entry},
    {0x0603B298, 0x0603A92C, (unsigned long)lift_a},           /* the lift (a door of kind 3, its third step):
                                                                   it moves itself, P1 and the camera */
    {0x060616B4, 0x06000354, (unsigned long)&hook_bup_tbl},    /* BUP_VECTOR: the 11 BUP wrappers' one literal */
    {0x06061494, 0x06000358, (unsigned long)&hook_bup_init_ptr},/* BUP_Init's (the cartridge check 0x06061380) */
    {0x06037930, POOL_BUCKETS, (unsigned long)pool_a},         /* the bucket literals (sole loaders 0x06037870,  */
    {0x06037A9C, POOL_BUCKETS, (unsigned long)pool_b},         /* 0x060379B6) now carry the capped copies */
    /* A mission's end keeps 8 KB of 0x06080000 at 0x002FE000 (0x0601E41C; four overlay callers) until the next load
       puts it back (0x0601E43C, from 0x060485D6): both heads jump to the stash entries (each its own literal) */
    {0x0601E41C, 0xD204D305, 0xD004402B},
    {0x0601E420, 0xD7056026, 0x00090009},
    {0x0601E430, 0x06080000, (unsigned long)stash_out_a},
    {0x0601E43C, 0xD304D205, 0xD004402B},
    {0x0601E440, 0xD7056026, 0x00090009},
    {0x0601E450, 0x06080000, (unsigned long)stash_back_a},
    {0x0603EB0C, 0x060FB064, (unsigned long)hurt_touch},  /* the touch test's hurts: their gates' literals */
    {0x0603FFD8, 0x060FB064, (unsigned long)hurt_touch},
    {0x06040584, 0x060FB064, (unsigned long)hurt_touch},
    {0x06040638, 0x060FB064, (unsigned long)hurt_touch},
    {0x06040AE0, 0x060FB064, (unsigned long)hurt_touch},
    {0x060414E8, 0x060FB064, (unsigned long)hurt_touch},
    {0x060423FC, 0x060FB064, (unsigned long)hurt_touch},
    {0x06042E18, 0x060FB064, (unsigned long)hurt_touch},
    {0x060436CC, 0x060FB064, (unsigned long)hurt_touch},
    {0x060438C4, 0x060FB064, (unsigned long)hurt_touch},
    {0x06043B84, 0x060FB064, (unsigned long)hurt_touch},
    {0x06043D1C, 0x060FB064, (unsigned long)hurt_touch},
    {0x06044238, 0x060FB064, (unsigned long)hurt_touch},
    {0x06046E24, 0x060FB064, (unsigned long)hurt_touch},
};
#define NLITS (sizeof lits / sizeof lits[0])

/* The touch test 0x060199E8 finds either player in a session (GBR+0x18), and 14 handlers (fire, the LIMIT explosions
   0x06046D20, enemies; test_br TOUCH_SITES) then hurt *0x060FB064: P2's touch hurt P1, and P2 took no fire,
   explosion or enemy hit. Each gate reads the toucher the test left in r9, and its hurt runs through hurt_touch
   (`mov.l lit,r14` gives it the literal, now hurt_touch). Read at boot only, as Bo's words (in .slow ahead of
   _keep: BRIP.BIN's tail is full); offline r9 is P1. */
static const patch16 touch16[] = {
    {0x0603EAEE, 0xD407, 0xDE07}, {0x0603EAF0, 0x6442, 0x6493}, {0x0603EAFC, 0x400B, 0x4E0B},
    {0x0603FF5C, 0xD41E, 0xDE1E}, {0x0603FF5E, 0x6442, 0x6493}, {0x0603FF6A, 0x400B, 0x4E0B},
    {0x06040536, 0xD413, 0xDE13}, {0x06040538, 0x6442, 0x6493}, {0x06040544, 0x400B, 0x4E0B},
    {0x060405C4, 0xD41C, 0xDE1C}, {0x060405C6, 0x6442, 0x6493}, {0x060405D2, 0x400B, 0x4E0B},
    {0x06040ABA, 0xD409, 0xDE09}, {0x06040ABC, 0x6442, 0x6493}, {0x06040AC8, 0x400B, 0x4E0B},
    {0x060414B4, 0xD40C, 0xDE0C}, {0x060414B6, 0x6442, 0x6493}, {0x060414C2, 0x400B, 0x4E0B},
    {0x060423DA, 0xD408, 0xDE08}, {0x060423DC, 0x6442, 0x6493}, {0x060423EC, 0x400B, 0x4E0B},
    {0x06042D6E, 0xD42A, 0xDE2A}, {0x06042D70, 0x6442, 0x6493}, {0x06042D7C, 0x400B, 0x4E0B},
    {0x060436AA, 0xD408, 0xDE08}, {0x060436AC, 0x6442, 0x6493}, {0x060436BC, 0x400B, 0x4E0B},
    {0x06043898, 0xD40A, 0xDE0A}, {0x0604389A, 0x6442, 0x6493}, {0x060438A6, 0x400B, 0x4E0B},
    {0x06043B5A, 0xD40A, 0xDE0A}, {0x06043B5C, 0x6442, 0x6493}, {0x06043B68, 0x400B, 0x4E0B},
    {0x06043CBC, 0xD417, 0xDE17}, {0x06043CBE, 0x6442, 0x6493}, {0x06043CCA, 0x400B, 0x4E0B},
    {0x060441CE, 0xD41A, 0xDE1A}, {0x060441D0, 0x6442, 0x6493}, {0x060441DC, 0x400B, 0x4E0B},
    {0x06046DC8, 0xD416, 0xDE16}, {0x06046DCA, 0x6442, 0x6493}, {0x06046DD6, 0x400B, 0x4E0B},
};
#define NTOUCH (sizeof touch16 / sizeof touch16[0])

/* In a session only (arm, disarm): VBlank-In's per-field RNG step and field counts (both move per step instead), and
   the debug teleport on P2's A (the session's is L+R). */
unsigned long view_ptr __attribute__((section(".savetail")));  /* the camera object the view readers see: this console's camera's image */
unsigned long zone_obj __attribute__((section(".savetail")));  /* the player whose zone the map is drawn for: this console's, never swapped */
/* The game's exits through SYS_EXECDMP (its cell 0x0600026C, lsnet LS_IGR_EXECDMP: 5 literals in 0.BIN, 0 in the 15
   overlays; the triggers: the lid, a file-system or stream failure, the CD library's own exits, scene 0x1B): in a
   session each is a leave, through lsnet's ls_sysres (Aether's guard, or the Lite stub), never the game's own. */
static void hook_exit(void)
{
    ls_sysres();
}
unsigned long exit_vec = (unsigned long)hook_exit;
static const patch32 sess32[] = {
    {0x0602FDB4, 0x060FB064, (unsigned long)hurt_hook},         /* the hurt's head's literal (its sole user) */
    {0x0603001C, 0x060FB064, (unsigned long)hurt_hook2},        /* the second hurt's (the arena's shots) */
    {0x060045BC, 0x0600026C, (unsigned long)&exit_vec},        /* the wrappers 0x060044D0/0x060044D8 */
    {0x06005E28, 0x0600026C, (unsigned long)&exit_vec},
    {0x06006054, 0x0600026C, (unsigned long)&exit_vec},
    {0x06060A7C, 0x0600026C, (unsigned long)&exit_vec},
    {0x06060B8C, 0x0600026C, (unsigned long)&exit_vec},
    {0x0600657C, 0x06024334, (unsigned long)hook_vbl_entry},    /* VBlank-In's RNG call (off): every field, first */
    {0x06023B24, 0x06024350, (unsigned long)cam_box_a},        /* the camera's mode 0 (the play camera), its table
                                                                   entry: then the arena's box (vs_cam_box) */
    {0x06023F50, STREAM_NOW, (unsigned long)hook_voice_now},    /* the stream camera's clock (0x06023F08, its sole
                                                                   literal): its cue walk's random cuts draw the RNG */
    /* The view readers of the camera object (NOTES.md, The camera readers): this console's camera's image */
    {0x0600F7E8, 0x060FB09C, (unsigned long)&view_ptr},         /* a 3D sound's volume (0x0600F782) */
    {0x0601039C, 0x060FB0A0, (unsigned long)&view_ptr},         /* the sky (0x060102F0) */
    {0x06034AAC, 0x060FB0A0, (unsigned long)&view_ptr},         /* the map draw (0x06034A64) */
    {0x06034A44, 0x060FB064, (unsigned long)&zone_obj},         /* the map draw's zone (0x060349F0, the slave's): its
                                                                   player's height zone picks the cells drawn */
};
static const patch16 sess16[] = {
    {0x06006558, 0x7001, 0x7000},                               /* VBlank-In: GBR+0x228 += 1 */
    {0x0600655E, 0x7001, 0x7000},                               /* VBlank-In: GBR+0x30C += 1 */
    {0x0601E5BC, 0xC530, 0xE000},                               /* P2's A-teleport (Bo's word) off */
    {0x0602FD94, 0xD407, 0xD007},                               /* the hurt 0x0602FD94 (22 calls): its head jumps */
    {0x0602FD96, 0x6442, 0x402B},                               /* to hurt_hook (Versus counts each hit) */
    {0x0602FD98, 0x5E41, 0x0009},
    {0x0602FFFC, 0xD407, 0xD007},                               /* the second hurt 0x0602FFFC (7 literals), alike */
    {0x0602FFFE, 0x6442, 0x402B},
    {0x06030000, 0x5E41, 0x0009},
    /* The view readers of the camera block read this console's camera's copy at spare GBR words (VIEW_*): */
    {0x06009A00, 0xC561, 0xC5BB},                               /* the projection 0x060099C4: yaw C2, pitch C0 */
    {0x06009A36, 0xC560, 0xC5BA},
    {0x06041626, 0xC562, 0xC5E2},                               /* a billboard 0x06041500: C4, C2, C0 */
    {0x0604162E, 0xC561, 0xC5BB},
    {0x06041636, 0xC560, 0xC5BA},
    {0x060443E6, 0xC561, 0xC5BB},                               /* a billboard 0x060443CA: C2 */
    {0x0603F382, 0xC562, 0xC5E2},                               /* a billboard 0x0603F374 (not in Ghidra's
                                                                   functions): C4, C0, C2, C4-C7 */
    {0x0603F38E, 0xC560, 0xC5BA},
    {0x0603F39A, 0xC561, 0xC5BB},
    {0x0603F40E, 0xC631, 0xC671},
    {0x060376D4, 0xC62C, 0xC6D9},                               /* the map's polygon pool 0x06037690: B0, B4, B8 */
    {0x060376D8, 0xC62D, 0xC6DA},
    {0x060376DC, 0xC62E, 0xC6DB},
};
#define VIEW_C0 0x174                                           /* GBR+0x174-0x177: C0, C2 */
#define VIEW_C4 0x1C4                                           /* GBR+0x1C4-0x1C7: C4, C6 */
#define VIEW_B0 0x364                                           /* GBR+0x364-0x36F: B0, B4, B8 (never used by
                                                                   the game: opcode and literal census, 0 in
                                                                   every dump) */
#define NS32 (sizeof sess32 / sizeof sess32[0])
#define NS16 (sizeof sess16 / sizeof sess16[0])

/* Overlay words in a session, each time the overlay is loaded (stock-checked as a table): MOV.BIN's frame count by
   the run (its frame is called 1-252 times a field: NOTES.md, Movies), and the title's idle timer (PRGTTL's "press
   Start" task 0x06079AAC: 572 frames, then the attract demo; its bf past the expiry becomes bra, whose delay slot's
   r8 = -1 is read only on the demo's path). */
static const patch16 mov16[] = {
    {0x0607812A, 0x7001, 0x7000},
};
static const patch16 ttl16[] = {
    {0x06079AB2, 0x8B02, 0xA002},
    {0x0607A96A, 0xA001, 0xA00D},   /* the character select's two-player branch (round 04, the arena) skips the
                                       first game's training rule (0x0607A974: on a save that never played, round 03
                                       whatever the mode; Bo's words then send it to Mission 1), and the store of
                                       GBR+0x1F2, which nothing reads (0 reads over 0.BIN and the 15 overlays) */
};
#define NMOV (sizeof mov16 / sizeof mov16[0])
#define NTTL (sizeof ttl16 / sizeof ttl16[0])
#define OVL_MOV (OVL[0] == 0x06078008 && OVL[1] == MOV_FRAME)
#define OVL_TTL (OVL[0] == 0x06078040 && OVL[1] == 0x060780FC)

/* ---- the frame wait's callers: a lockstep step after these (return addresses), never after a load's ---- */

static const unsigned long sites_main[] = {
    0x0601DF18,                     /* the mission frame */
    0x06047C88,                     /* scenes 1, 4, 0x20 */
    0x06033002, 0x06033086,         /* the "press A" pages */
};
static const unsigned long sites_ttl[] = { 0x06078054, 0x0607810A, 0x06078EA0 };  /* PRGTTL.BIN: title, menus */
static const unsigned long sites_ship[] = { 0x06078016, 0x06080A8C };            /* BSHIP.BIN */
#define SITE_STF 0x06078012                                                         /* PRGSTF.BIN */

unsigned long near_cell[4] __attribute__((section(".savetail")));          /* each seat's camera copy (its object bytes: position at +0x30), then P1's and
                                        P2's objects: near_a */
unsigned char near_on __attribute__((section(".savetail")));

/* ---- the cameras' state: what the camera handler keeps from frame to frame (NOTES.md, Two cameras) ---- */

typedef struct { unsigned long addr; unsigned short len; } span;
static const span cam_spans[] = {
    {0, 0x50},                      /* the camera object (address at run time) */
    {GBR + 0xB0, 0x0E},             /* the camera block: position copies, focus (GBR+0xBE is the round advance's) */
    {GBR + 0xC0, 0x18},             /* angles, trail, yaw */
    {0x0602370C, 0x14},             /* the module's statics */
    {0x060237AC, 0x0C},
    {0x060237B8, 0x10},
    {0x06023CC8, 0x18},             /* both trails */
    {0x060245B8, 0x14},
    {0x06026420, 0x14},             /* shake */
    {0x060264D8, 0x10},
    {0x06008D6C, 0x64},             /* the view matrix at the matrix stack's top (GBR+0x94 = 0x06008D6C in play) */
    {0x060FB0C8, 0x18},             /* the camera's globals beside the object table */
    {GBR + 0x2E, 0x02},
};
#define NSPANS (sizeof cam_spans / sizeof cam_spans[0])
#define CAM_BYTES 0x180
#define CAM_GBR 0x50                /* the GBR spans' place in a camera's copy: GBR+0xB0 (0x0E bytes), GBR+0xC0 (0x18) */
#define CAM_TARGET 3                /* the camera object's byte: its target slot (table 0x06023CAC) */
#define CAM_FOLLOW 0x00             /* byte 0, the mode (handler table 0x06023B24): 0 the missions' play camera (0x06024350: the controller and smooth camera; mode 7 is the drop-in's, low and close in the arena: measured) */

static struct {
    unsigned long seed;
    unsigned long bad;              /* the first patch whose stock word did not match (nothing was written) */
    unsigned long unknown;          /* frame waits from a caller no table names (never a step) */
    unsigned long cam_obj;
    unsigned short local;           /* this console's game word at the last parse */
    unsigned short held[2], edge[2];/* the run's words, as the game reads them */
    unsigned short nonce;
    signed char seat;               /* this console's seat (-1 until the probe finds it) */
    unsigned char probe;            /* probe runs left */
    unsigned char drain;            /* after the probe: runs the nonces may still arrive (the helper's delay, at most) */
    unsigned char cam_on;           /* both cameras: in a session, once a camera object ran */
    unsigned char target;           /* the target slot the game set (0: the players) */
    unsigned char playing;          /* the voice stream was playing at the last step */
    unsigned char voice;            /* voice lines started (bit 0 goes up), counted at the steps */
    unsigned char vflag[2];         /* each seat's voice bits in the run's bundle */
    unsigned char vpos[2];          /* ... and its position bits */
    unsigned char passed;           /* this console's line passed the navigator's point at the last step */
    br_pads pads;
    unsigned short stick;           /* this console's stick at the last parse (br_stick: 0 for none) */
    unsigned char ana[2], ax[2], ay[2];     /* each seat's stick in the run (br_axes): the game's type 7, X, Y */
    br_team team;
    unsigned char down[2];          /* a seat downed by a hit with no crystals, until it respawns at its partner */
    unsigned char over;             /* both were down: the game's own game over is under way */
    unsigned char walk;             /* P2 dropped in with P1 and comes beside it when P1 has landed (Mission 1) */
    unsigned char cam_ran;          /* the camera object ran since the last step (else the view is the game's own) */
    unsigned char mfield, mrun;     /* fields counted by the pad step; the field of the movie's last run */
    unsigned long vs_menu_task;     /* the MODE SELECT task whose VS MODE row is in */
    unsigned char save_in;          /* the session's save moved from its staging to its home (first BUP init) */
    br_vs vs;                       /* the Versus match (br_vs.h), in the arena only */
    unsigned char vs_on;            /* the step is in the Versus arena (two-player mode, round 04, in play) */
    unsigned char vs_hit[2];        /* each seat was hit this step (vs_hurt) */
    unsigned char in_movie;         /* the runs of a movie (the rig takes no snapshot there: its hold would pace the
                                       movie's frame calls to one a field, HARNESS only) */
    unsigned long offered;          /* the movie's run whose pad went up, plus 1 */
} G __attribute__((section(".hbss2")));
static unsigned char cam_img[2][CAM_BYTES] __attribute__((section(".hole"), aligned(4)));


static unsigned long ls_hash(void)
{
    unsigned long v = RNG_STATE ^ G32(0x0C) << 8, p;

    p = P1_OBJ;
    if (p >= 0x06000000 && p < 0x06100000)
        v ^= W32(p + 0x30) ^ W32(p + 0x38) >> 3;
    p = P2_OBJ;
    if (p >= 0x06000000 && p < 0x06100000)
        v ^= W32(p + 0x34) ^ W32(p + 0x38) >> 5;
    return ls_fold(v);
}

static int apply16(const patch16 *t, int n, int on)
{
    int i;

    for (i = 0; i < n; i++)
        if (W16(t[i].addr) != (on ? t[i].stock : t[i].word))
            return i + 1;
    for (i = 0; i < n; i++)
        W16(t[i].addr) = on ? t[i].word : t[i].stock;
    return 0;
}

static int apply32(const patch32 *t, int n, int on)
{
    int i;

    for (i = 0; i < n; i++)
        if (W32(t[i].addr) != (on ? t[i].stock : t[i].word))
            return i + 1;
    for (i = 0; i < n; i++)
        W32(t[i].addr) = on ? t[i].word : t[i].stock;
    return 0;
}

/* ---- the cameras ---- */

static unsigned long span_at(int k)
{
    return k ? cam_spans[k].addr : G.cam_obj;
}

static void cam_save(unsigned char *to)
{
    unsigned int k, i;

    for (k = 0; k < NSPANS; k++)
        for (i = 0; i < cam_spans[k].len; i++)
            *to++ = *(volatile unsigned char *)(span_at(k) + i);
}

static void cam_load(const unsigned char *from)
{
    unsigned int k, i;

    for (k = 0; k < NSPANS; k++)
        for (i = 0; i < cam_spans[k].len; i++)
            *(volatile unsigned char *)(span_at(k) + i) = *from++;
}

/* What the game wrote since the last run: into both cameras where they agree (a mode, a shake, a cutscene's target:
   the same on every console, as both cameras' copies are); where they differ (each camera's own motion) the game's
   write is not taken, on every console alike. The target slot is the game's own, kept apart. */
static void cam_merge(void)
{
    unsigned int k, i, n = 0;
    unsigned char v, *a = cam_img[0], *b = cam_img[1];

    for (k = 0; k < NSPANS; k++)
        for (i = 0; i < cam_spans[k].len; i++, n++) {
            v = *(volatile unsigned char *)(span_at(k) + i);
            if (!k && i == CAM_TARGET) {
                G.target = v;
                continue;
            }
            if (a[n] == b[n] && v != a[n])
                a[n] = b[n] = v;
        }
}

/* The player views swapped for P2's camera pass: the controller reads P1's object and pad directly. */
static __attribute__((noinline)) void cam_swap(void)
{
    unsigned long p = P1_OBJ;
    unsigned long w = G32(0x5C);

    P1_OBJ = P2_OBJ;
    P2_OBJ = p;
    G32(0x5C) = G32(0x60);
    G32(0x60) = w;
}

/* The view readers' camera (sess16, sess32): GBR+0xB0's 12 bytes and GBR+0xC0's 8 at the VIEW_ words, the object. */
static void view_set(const volatile unsigned char *b, const volatile unsigned char *c, unsigned long obj)
{
    int i;

    for (i = 0; i < 4; i++) {
        G8(VIEW_C0 + i) = c[i];
        G8(VIEW_C4 + i) = c[4 + i];
    }
    for (i = 0; i < 12; i++)
        G8(VIEW_B0 + i) = b[i];
    view_ptr = obj;
}

/* Off the cameras (no camera object this frame, the probe's runs): the game's own camera is everyone's. */
static void view_live(void)
{
    view_set((const volatile unsigned char *)(GBR + 0xB0), (const volatile unsigned char *)(GBR + 0xC0),
             W32(0x060FB09C));
    zone_obj = P1_OBJ;
}

/* The view matrix (the matrix stack's top) from a camera's copy: the frame's drawing is this console's. */
static void view_matrix(const unsigned char *from)
{
    unsigned int k;

    for (k = 0; k < NSPANS; k++) {
        if (cam_spans[k].addr == 0x06008D6C) {
            unsigned int i;
            for (i = 0; i < cam_spans[k].len; i++)
                *(volatile unsigned char *)(0x06008D6C + i) = from[i];
            return;
        }
        from += cam_spans[k].len;
    }
}

/* After the cameras: the game's camera state is the agreed one (seat 0's copy, the same on every console) for every
   reader that is not a view reader; the view matrix and the view readers' copies are this console's camera. */
static void cam_leave(void)
{
    const unsigned char *mine = cam_img[br_view_seat(G.seat)];
    unsigned long p2 = P2_OBJ;

    cam_load(cam_img[0]);                     /* the agreed camera for the simulation */
    view_matrix(cam_img[br_view_seat(G.seat)]);
    view_ptr = (unsigned long)cam_img[br_view_seat(G.seat)];
    view_set(mine + CAM_GBR, mine + CAM_GBR + 0x0E, view_ptr);
    zone_obj = br_view_seat(G.seat) && p2 >= 0x06000000 && p2 < 0x06100000 && p2 != P1_OBJ ? p2 : P1_OBJ;
}

extern void cam_call(unsigned long fn, unsigned long obj);

#ifdef HARNESS
#define CAM_TRACE(n) do { if (LS_MBP[0x160]) { LS_MBP[0x161] = (n); while (LS_MBP[0x161]) ; } } while (0)
#else
#define CAM_TRACE(n)
#endif

/* In place of the camera object's handler (hook_cam_entry saves and restores what the stock handler's caller sees).
   Offline: the stock handler. In a session: P1's camera, then P2's (target slot 0 with P2's object and pad as P1's), each
   from its own state; each player's update reads its own camera (hook_player); then the agreed camera (seat 0's) is
   left in place for every other reader, and this console's camera for the view readers (cam_leave). */
void hook_cam(unsigned long obj)
{
    int s;

    if (!S.armed || G.seat < 0) {
        if (G.cam_on) {                     /* the session ended: P1's camera, as the stock game has it */
            cam_load(cam_img[0]);
            G.cam_on = near_on = 0;
        }
        CAM_TRACE(1);
        cam_call(CAM, obj);
        CAM_TRACE(2);
        if (S.armed)
            view_live();
        G.cam_ran = 1;
        return;
    }
    if (!G.cam_on || G.cam_obj != obj) {    /* a new camera object (a round's start): both from it */
        G.cam_obj = obj;
        cam_save(cam_img[0]);
        cam_save(cam_img[1]);
        G.target = cam_img[0][CAM_TARGET];
        G.cam_on = 1;
    } else {
        cam_merge();
    }
    for (s = 0; s < 2; s++) {
        cam_img[s][CAM_TARGET] = G.target ? G.target : 0;   /* slot 0: 0x060FB064, P2 in its pass */
        if (G.vs_on)
            cam_img[s][0] = CAM_FOLLOW;       /* the arena's fixed two-player framing (mode 0x0C) -> each its player */
        cam_load(cam_img[s]);
        if (s)
            cam_swap();
        cam_call(CAM, obj);
        if (s)
            cam_swap();
        cam_save(cam_img[s]);
    }
    cam_leave();
    G.cam_ran = 1;
    *(volatile unsigned char *)(obj + CAM_TARGET) = G.target;
    near_cell[0] = (unsigned long)cam_img[0];
    near_cell[1] = (unsigned long)cam_img[1];
    near_cell[2] = P1_OBJ;
    near_cell[3] = P2_OBJ >= 0x06000000 && P2_OBJ < 0x06100000 ? P2_OBJ : P1_OBJ;
    near_on = 1;
}

/* The camera block as each player's update reads it: its own camera's (the turn toward the yaw at 0x0602A396, the
   camera-relative moves at 0x0602AB64, the heading reset at 0x06029E58 ...), then this console's again. */
void hook_player(unsigned long obj)
{
    unsigned char keep[0x26];
    const unsigned char *mine;
    int i;

    if (!G.cam_on) {
        cam_call(PLAYER, obj);
        return;
    }
    mine = cam_img[*(volatile unsigned char *)(W32(obj + 4) + 2) & 0x80 ? 1 : 0] + CAM_GBR;
    for (i = 0; i < 0x26; i++) {
        keep[i] = G8(i < 0x0E ? 0xB0 + i : 0xC0 + i - 0x0E);
        G8(i < 0x0E ? 0xB0 + i : 0xC0 + i - 0x0E) = mine[i];
    }
    cam_call(PLAYER, obj);
    for (i = 0; i < 0x26; i++)
        G8(i < 0x0E ? 0xB0 + i : 0xC0 + i - 0x0E) = keep[i];
}

/* "Is this object near the camera?" (0x06019A4C: r1 = the object, r8 = the radius; 0x06019A52: r4-r6 = the point):
   objects far from the camera do not run (crystals, survivors: 6 + 1 callers). The camera here is this console's, so in a
   session the answer is "near either player's camera (both copies, the same on every console) or either player": a
   room camera (mode 3) holds both copies in P1's room, and a survivor near P2 alone must still run. r0 = 0 near, -1 not; r8 = the
   radius squared and r9 = the camera object, as the stock test leaves them. */
extern void near_a(void), near_b(void);
__asm__(".text\n.global _near_a\n_near_a:\n"
        "  mov.l @(0x30,r1),r4\n  mov.l @(0x34,r1),r5\n  mov.l @(0x38,r1),r6\n"
        ".global _near_b\n_near_b:\n"
        "  mov.l 1f,r0\n  mov.b @r0,r0\n  tst r0,r0\n  bf 2f\n  mov.l 3f,r0\n  jmp @r0\n  nop\n"
        "2: dmuls.l r8,r8\n  sts mach,r8\n  sts.l pr,@-r15\n  mov.l 4f,r9\n  mov.l 5f,r0\n  jsr @r0\n  nop\n"
        "  tst r0,r0\n  bt 6f\n  mov.l 4f,r9\n  add #4,r9\n  mov.l 5f,r0\n  jsr @r0\n  nop\n"
        "  tst r0,r0\n  bt 6f\n  mov.l 4f,r9\n  add #8,r9\n  mov.l 5f,r0\n  jsr @r0\n  nop\n"
        "  tst r0,r0\n  bt 6f\n  mov.l 4f,r9\n  add #12,r9\n  mov.l 5f,r0\n  jsr @r0\n  nop\n"
        "6: lds.l @r15+,pr\n  mov.l 7f,r9\n  rts\n  mov.l @r9,r9\n"
        "  .align 2\n1: .long _near_on\n3: .long 0x06019A52\n4: .long _near_cell\n5: .long 0x06019A58\n"
        "7: .long 0x060FB09C\n");

/* "Can the camera see this object?" (0x0603D4B4: a ray from the camera object to r1's position through the map,
   r0 = 0 seen; 4 callers: whether an object is visible, and with it whether it runs). In a session: seen from either
   player's camera (both copies, the same on every console). The test's body (0x0603D4E4) loads the camera from the
   cell r2 points at and returns through the PR it pops. No PC-relative load sits in a delay slot. */
extern void los_a(void);
__asm__(".text\n.global _los_a\n_los_a:\n"
        "  mov.l 1f,r0\n  mov.b @r0,r0\n  tst r0,r0\n  bf 2f\n  mov.l 3f,r0\n  jmp @r0\n  nop\n"
        "2: sts.l pr,@-r15\n  mova 4f,r0\n  mov.l r0,@-r15\n  mov.l 6f,r2\n  mov.l 5f,r0\n  jmp @r0\n  nop\n"
        "  .align 2\n4: tst r0,r0\n  bt 7f\n  mova 8f,r0\n  mov.l r0,@-r15\n  mov.l 6f,r2\n  add #4,r2\n"
        "  mov.l 5f,r0\n  jmp @r0\n  nop\n"
        "  .align 2\n8: nop\n7: lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long _near_on\n3: .long 0x0603D4B4\n5: .long 0x0603D4E4\n6: .long _near_cell\n");

/* The area window's reference (0x060185F8, entered through its own head: the cells around it are switched on and
   off, and with them the objects in them): the camera object when GBR+0x2D >= 1 or GBR+0x43 (a scripted scene),
   else P1. In a session the camera is P1's camera copy (seat 0's, the same on every console), never this console's.
   Clobbers r0, r3, r4, r8 as the stock routine does; the stores are no PC-relative loads in a delay slot. */
extern void hook_ref(void);
__asm__(".text\n.global _hook_ref\n_hook_ref:\n"
        "  mov.l 1f,r3\n  mov.b @r3,r3\n  mov.l 2f,r4\n  tst r3,r3\n  bt 3f\n  mov.l 4f,r4\n"
        "3: mov #1,r8\n  mov.b @(0x2d,gbr),r0\n  cmp/ge r8,r0\n  bt 5f\n  mov.b @(0x43,gbr),r0\n  tst r0,r0\n"
        "  bf 5f\n  mov.l 6f,r4\n5: mov.l @r4,r0\n  mov.l 7f,r3\n  rts\n  mov.l r0,@r3\n"
        "  .align 2\n1: .long _near_on\n2: .long 0x060FB09C\n4: .long _near_cell\n6: .long 0x060FB064\n"
        "7: .long 0x060FB0C4\n");

/* The area window's pass 0x06018620 (the window object's handler, installed by its set-up 0x060185B8 from the literal
   0x060185F4): P1's x/z sweep 0x06018664 (r2 0, bytes 0x060FD8FA + 4i, cursors 0x060FFF70), then, when GBR+0x18, P2's
   (r2 1, 0x060FD8FB, 0x060FFF74), then 0x06018468 keeps each record's object while either byte is 0. The stock P2 pass
   reads the same reference (*0x060FB0C4) and last position (0x06018658) as P1's, and nothing sets up P2's cursors (0 in
   every dump: its sweeps walk from address 0). Here win_first (the literal's new target) sets up P2's window once, then
   win_a is the handler: the stock P1 pass, P2's on its own reference (the stock rule: a camera in camera rooms, here
   P2's camera copy, else P2) and its own last position, then the stock keep/drop. */
extern void win_a(void);
extern void win_call(unsigned long fn, long x, long z);
static unsigned long win2_last[3] __attribute__((section(".savetail")));
static unsigned char win2_ok __attribute__((section(".savetail")));

static unsigned long win2_ref(void)
{
    unsigned long p2 = P2_OBJ;

    if (p2 < 0x06000000 || p2 >= 0x06100000)
        return 0;
    if ((signed char)G8(0x2D) >= 1 || G8(0x43))
        return near_on ? near_cell[1] : 0;
    return p2;
}

/* P2's pass (when GBR+0x18): its window set up as 0x060185B8 sets up P1's (all P2 bytes out, then 0x060184C6 from
   P2's reference), then its sweep 0x06018664 each call, with P2's reference in 0x060FB0C4 and P2's last position in
   0x06018658 for the call; both restored after. reset: a new set-up (win_first). */
void win_p2(long reset)
{
    unsigned long ref, keep, last[3];
    long i, n;

    if (reset) {
        win2_ok = 0;
        return;
    }
    if (!G8(0x18) || !(ref = win2_ref()))
        return;
    keep = W32(0x060FB0C4);
    W32(0x060FB0C4) = ref;
    for (i = 0; i < 3; i++) {
        last[i] = W32(0x06018658 + 4 * i);
        W32(0x06018658 + 4 * i) = win2_last[i];
    }
    if (!win2_ok) {
        n = (long)G32(0x390);
        for (i = 0; i < n; i++)
            *(volatile unsigned char *)(0x060FD8FB + 4 * i) = 0xFF;
        win_call(0x060184C6, (short)(W32(ref + 0x30) >> 16), (short)(W32(ref + 0x38) >> 16));
        for (i = 0; i < 3; i++)
            W32(0x06018658 + 4 * i) = W32(ref + 0x30 + 4 * i);
        win2_ok = 1;
    } else {
        win_call(0x06018664, 0, 0);
    }
    for (i = 0; i < 3; i++) {
        win2_last[i] = W32(0x06018658 + 4 * i);
        W32(0x06018658 + 4 * i) = last[i];
    }
    W32(0x060FB0C4) = keep;
}

/* win_call(fn, x, z): fn with r2 = 1, r4 = x, r5 = z, r6/r7 = P2's bytes and cursors; the stock sweeps clobber r8-r14. */
__asm__(".text\n.global _win_call\n_win_call:\n"
        "  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n  mov.l r12,@-r15\n"
        "  mov.l r13,@-r15\n  mov.l r14,@-r15\n  sts.l pr,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n"
        "  mov r4,r0\n  mov r5,r4\n  mov r6,r5\n  mov #1,r2\n  mov.l 1f,r6\n  mov.l 2f,r7\n  jsr @r0\n  nop\n"
        "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  lds.l @r15+,pr\n  mov.l @r15+,r14\n  mov.l @r15+,r13\n"
        "  mov.l @r15+,r12\n  mov.l @r15+,r11\n  mov.l @r15+,r10\n  mov.l @r15+,r9\n  rts\n  mov.l @r15+,r8\n"
        "  .align 2\n1: .long 0x060FD8FB\n2: .long 0x060FFF74\n");

/* win_first: the window's first call after its set-up: win_a becomes its handler (r1 = the object, the handler at
   r1 - 4), P2's window is to be set up (win_p2(1)), then win_a. win_a: the stock pass (the reference, P1's sweep), P2's
   own (win_p2(0)), then the stock keep/drop 0x06018468; r1 is kept for the caller as the stock keeps it. */
__asm__(".text\n.global _win_first\n_win_first:\n"
        "  mov.l 1f,r0\n  mov r1,r2\n  add #-4,r2\n  mov.l r0,@r2\n"
        "  sts.l pr,@-r15\n  mov.l r1,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n  mov.l 2f,r0\n  jsr @r0\n"
        "  mov #1,r4\n  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r1\n  lds.l @r15+,pr\n"
        ".global _win_a\n_win_a:\n"
        "  sts.l pr,@-r15\n  mov.l 3f,r0\n  jsr @r0\n  nop\n"
        "  mov #0,r2\n  mov.l 4f,r6\n  mov.l 5f,r7\n  mov.l 6f,r0\n  jsr @r0\n  nop\n"
        "  mov.l r1,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  mov #0,r4\n"
        "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r1\n"
        "  lds.l @r15+,pr\n  mov.l 7f,r0\n  jmp @r0\n  nop\n"
        "  .align 2\n1: .long _win_a\n2: .long _win_p2\n3: .long 0x060185F8\n4: .long 0x060FD8FA\n5: .long 0x060FFF70\n"
        "6: .long 0x06018664\n7: .long 0x06018468\n");

/* The map's cell query 0x0603D468 (x r4, y r5, z r6; 14 calls), entered through its own head: the stock reads any
   index, and a room box's downward scans (0x0603DE8C, by dt to 0) start at y = 0 and walk below the map into the
   drawing's colour tables, which differ with each console's timing (a trigger's box y-min was -18 on one console,
   -5 on the other). Here an index outside the map (W*D*H at GBR+0x32/0x36/0x34) is a wall (class 1), the same on
   every console; inside it, the stock's lookup. Leaves r12 (the class table) and r13 (W) as the stock does. */
extern void cell_q(void);
__asm__(".text\n.global _cell_q\n_cell_q:\n"
        "  mov.w @(0x32,gbr),r0\n  mov r0,r13\n  mov.w @(0x36,gbr),r0\n  mulu.w r13,r0\n  sts macl,r0\n"
        "  muls.w r5,r0\n  sts macl,r5\n  mov.w @(0x32,gbr),r0\n  muls.w r6,r0\n  sts macl,r6\n  add r5,r4\n  add r6,r4\n"
        "  mov.w @(0x36,gbr),r0\n  mulu.w r13,r0\n  sts macl,r12\n  mov.w @(0x34,gbr),r0\n  mul.l r0,r12\n"
        "  sts macl,r12\n  cmp/hs r12,r4\n  bt 9f\n  mov.l 1f,r12\n  mov.l @r12,r12\n  add r4,r12\n  mov.b @r12,r0\n"
        "  mov.l 2f,r12\n  mov.b @(r0,r12),r0\n  and #0x7f,r0\n  rts\n  cmp/eq #1,r0\n"
        "9: mov.l 2f,r12\n  mov #1,r0\n  rts\n  cmp/eq #1,r0\n"
        "  .align 2\n1: .long 0x060CA010\n2: .long 0x0601FBDC\n");

/* ---- the pads ---- */

/* The run's words into the game: P1 and P2's held and edge words, types and sticks (the stock pad step after the
   parse copies a connector's type into its seat's record, and a 7's stick from the analog tables; the player's
   input fetch 0x0602AE00 reads them, its move 0x0602C07E takes the stick for a 7). */
static void feed_tables(void)
{
    int i;

    for (i = 0; i < 12; i++)
        PAD_TYPE[i] = i < 2 ? (G.ana[i] ? 7 : 3) : 0;
    for (i = 0; i < 2; i++) {
        AX_X[i] = G.ax[i];
        AX_Y[i] = G.ay[i];
        AX_R[i] = AX_L[i] = 0;
    }
    PAD_HELD[0] = G.held[0];
    PAD_HELD[1] = G.held[1];
    PAD_EDGE[0] = G.edge[0];
    PAD_EDGE[1] = G.edge[1];
}

/* The pad step's map after its parse call (0x06006C2E: P1 and P2's words GBR+0x64-0x6B and records from the
   tables), entered with the PR its pad step pushes (its epilogue pops it). */
extern void pad_map(void);
__asm__(".text\n.global _pad_map\n_pad_map:\n  sts.l pr,@-r15\n  mov.l 1f,r0\n  jmp @r0\n  nop\n"
        "  .align 2\n1: .long 0x06006C2E\n");

/* At the step: the run's pads into the game's words and records, each record's stick too (a 3's centred: the map
   copies a 7's only). */
static void feed(void)
{
    feed_tables();
    pad_map();
    W16(REC_P1 + 10) = (unsigned short)(G.ax[0] << 8 | G.ay[0]);
    W16(REC_P2 + 10) = (unsigned short)(G.ax[1] << 8 | G.ay[1]);
}

/* The clock the game reads, the same on every console in a session (it seeds the second and third generators at each
   round's start): a date from the session's seed. */
static unsigned char bcd(unsigned long v, unsigned int n)
{
    v %= n;
    return (unsigned char)(v / 10 << 4 | v % 10);
}

static void rtc(void)
{
    RTC[0] = 0x19;
    RTC[1] = 0x98;
    RTC[2] = 0x05;
    RTC[3] = 0x06;
    RTC[4] = bcd(G.seed, 24);
    RTC[5] = bcd(G.seed >> 8, 60);
    RTC[6] = bcd(G.seed >> 16, 60);
}

static __attribute__((noinline)) void leave_watch(int held)
{
    ls_leave_watch(held);
}

/* The leave while no pad step runs: ls_wait holds it off, and a hung main loop gets one per ~40 fields, then none for
   minutes. After VB_WAIT fields in ls_wait or VB_HUNG anywhere (longer than any load, so the main loop is not inside
   an SMPC command of its own), hook_vbl asks for the pads every 4th field with the game's own routine and reads
   Start+A+B+C from the SMPC, once per answer. */
#define SMPC       ((volatile unsigned char *)0x20100060)
#define SMPC_SR    1
#define SMPC_SF    3
#define SMPC_IREG0 (*(volatile unsigned char *)0x20100001)
#define OREG       ((volatile unsigned char *)0x20100021)       /* every other byte */
#define PAD_ASK    0x06007164                       /* the game's INTBACK for pads (skipped while PAD_ASKED) */
#define PAD_ASKED  (*(volatile unsigned char *)0x060FF09C)
#define PAD_CLOCK  ((volatile unsigned long *)0x060560E0)       /* a clock read wanted; one in the SMPC, for the parser */
#define VB_WAIT    60
#define VB_STR(n) VB_STR_(n)
#define VB_STR_(n) #n
#define VB_HUNG    720
static struct { unsigned short quiet; unsigned char asked; } vb __attribute__((section(".hbss2")));

#ifdef LS_STUCK
/* Longs from r15 at VBlank-In's first call to what it interrupted (past its own and the BIOS dispatcher's pushes). */
#define VB_PR 20
#define VB_PC 30
#define VB_SR 31
#define MAP_DONE (*(volatile unsigned char *)0x2603494F)     /* the slave's map job has ended */
#endif

void hook_vbl(const unsigned int *sp)
{
    volatile unsigned char *o = OREG;
    int i, id;
#ifdef LS_STUCK
    unsigned int *v = ls_stuck();

    if (v) {
        v[0] = sp[VB_PC];
        v[1] = sp[VB_SR];
        v[2] = sp[VB_PR];
        v[3] = (unsigned int)G8(0) << 24 | MAP_DONE << 16 | W16(0x060FFC3C);
    }
#else
    (void)sp;
#endif

    if ((vb.quiet < VB_HUNG && LS_WAITED != 2) || SMPC[SMPC_SF] & 1)
        return;
    if (vb.asked) {
        vb.asked = 0;
        id = *o;
        for (i = 6; o += 2, --i && *o == 0xFF; )        /* a multitap's empty sockets */
            ;
        id = (id == 0xF1 || id == 0x16) && *o < 0x20 && LS_LEAVE_RAW(o[2], o[4]);
        LS_LEAVE_4(leave_watch, id);
    }
    if (vb.quiet & 3 || PAD_CLOCK[0] | PAD_CLOCK[1])
        return;
    if (SMPC[SMPC_SR] & 0x20)
        SMPC_IREG0 = 0x40;                              /* more data waits: drop it */
    for (i = 1300; i; i--)                              /* with PAD_ASK's own wait, 300 us from V-BLANK-IN */
        __asm__ volatile("");
    PAD_ASKED = 0;
    CALL(PAD_ASK)();
    vb.asked = 1;
}

/* In place of the pad step's parser call (VBlank-In once a frame; MOV.BIN's own polls): the stock parser, then this
   console's word and stick (the first pad on port 1, as the game takes P1; kept when the call parses no pads: the
   clock, a part, none ready, and the tables hold the run's pads), A+B+C+Start's leave, and in a session the run's
   words in place of the pads (in a movie, the run's skip for one call: hook_movie). Counts the fields. */
long hook_parse(void)
{
    int i;

    if (S.armed)
        PAD_TYPE[0] = BR_NO_PARSE;
    CALL(PARSE)();
    vb.quiet = 0;
    G.mfield++;
    if (PAD_TYPE[0] != BR_NO_PARSE) {
        G.local = 0;
        G.stick = 0;
        for (i = 0; i < 6; i++)
            if (PAD_TYPE[i]) {
                G.local = PAD_HELD[i];
                G.stick = PAD_TYPE[i] == 7 ? br_stick(7, AX_X[i], AX_Y[i]) : 0;
                break;
            }
    }
    leave_watch((G.local & BR_LEAVE) == BR_LEAVE);
    if (S.armed)
        feed_tables();
    if (S.armed)
        rtc();
    return 0;
}

/* In place of "has the voice line ended?" (0x0604BDE2; a voice line streams from each console's own CD, so it ends
   at a different step on each): in a session, ended only at the run whose bundle says every seat's own line (this
   one, by the count of lines started) has ended, so every console leaves the wait at one run. Movies keep the
   console's own (they step nothing). The stock side effect (0x06056134 = 0) as on an end. */
long hook_voice(void)
{
    long st = voice_stat(VOICE);
    int done = st == 0 || st == 5;
    unsigned char sc = G8(0);

    if (S.armed && sc != SCENE_MOV1 && sc != SCENE_MOV2)
        done = br_voice_done(G.voice, G.vflag[0], G.vflag[1]);
    if (!done)
        return 0;
    W32(0x06056134) = 0;
    return 1;
}

/* In place of the navigator's "has the line passed this point?" (0x0601D5F0's call: it starts the next line and ends
   that task): in a session, passed only at the run whose bundle says every seat's own current line has passed the
   point (the hook asks for the one point it is called with, 0x4000, at each step). */
long hook_voice_pos(long at)
{
    unsigned char sc = G8(0);

    if (S.armed && at == 0x4000 && sc != SCENE_MOV1 && sc != SCENE_MOV2)
        return br_voice_pos_done(G.voice, G.vpos[0], G.vpos[1]);
    return voice_pos(at);
}

/* In place of the voice stream's play position (0x0604BEE0, read by 0x06038B38: a talking model's mouth and moves are
   keyed to it): each console's CD plays its own, so in a session the position is the game's own clock for no CD,
   GBR+0x30C fields x 0x170 samples (0x06038B5C, its GBR+0x1F == 4 path), which the session steps by the frame. The
   stream camera's read of the other stream (STREAM_NOW, sess32) comes here in a session too. */
long hook_voice_now(void)
{
    unsigned char sc = G8(0);

    if (S.armed && sc != SCENE_MOV1 && sc != SCENE_MOV2)
        return (long)G32(0x30C) * 0x170;
    return voice_now();
}

extern void scene_call(long scene);

/* The pits (a fall below the round, a pit box), which test P1 only: in a session each seat that is not down is tested,
   P2 as P1 (P1's word points at P2, as the game's player update does), so its game over is the death hook's: that seat
   is down; a seat that is down is not tested again (it falls on, frozen, until it respawns at its partner). */
static void pit(unsigned long fn, unsigned long obj)
{
    unsigned long p1 = P1_OBJ, p2 = P2_OBJ;

    if (!S.armed || G.seat < 0) {
        cam_call(fn, obj);
        return;
    }
    if (!G.down[0])
        cam_call(fn, obj);
    if (!G.down[1] && p2 >= 0x06000000 && p2 < 0x06100000 && p2 != p1) {
        P1_OBJ = P2_OBJ;
        cam_call(fn, obj);
        P1_OBJ = p1;
    }
}

/* The rescue test (0x06039274, a survivor's handler 0x060389A0 calls it while the survivor is not rescued: P1 near it
   with 5 crystals or more rescues it, the game's one rescue count and list, the crystals spent from P1's count, which
   the team's pool mirrors): in a session P2 is tested too (P1's word at P2, as the pits); the seat that rescued it is
   the team's (br_rescue: each seat's part for the results). */
#define RESCUED(o) (*(volatile unsigned char *)((o) + 5) != 0)
extern void rescue_stock(void);
void hook_rescue(unsigned long obj)
{
    unsigned long p1 = P1_OBJ, p2 = P2_OBJ;
    int s;

    if (!S.armed || G.seat < 0) {
        cam_call((unsigned long)rescue_stock, obj);
        return;
    }
    for (s = 0; s < 2; s++) {
        if (G.down[s] || RESCUED(obj))
            continue;
        if (s) {
            if (p2 < 0x06000000 || p2 >= 0x06100000 || p2 == p1)
                continue;
            P1_OBJ = P2_OBJ;
        }
        cam_call((unsigned long)rescue_stock, obj);
        P1_OBJ = p1;
        if (RESCUED(obj))
            br_rescue(&G.team, s);
    }
}

/* The rescue test's first words, moved for its head (then its own code from 0x0603927A). */
__asm__(".text\n.global _rescue_stock\n_rescue_stock:\n"
        "  sts.l pr,@-r15\n  mov.l 1f,r2\n  mov.l @r2,r2\n  mov.l 2f,r0\n  jmp @r0\n  nop\n"
        "  .align 2\n1: .long 0x060FB064\n2: .long 0x0603927A\n");

void hook_fall(unsigned long obj)
{
    pit(PIT_FALL, obj);
}

void hook_box(unsigned long obj)
{
    pit(PIT_BOX, obj);
}

/* In place of the hit-with-no-crystals' game over (0x0602FF2C, r7 = 0x0B): in a session that seat is down (its pad
   is no one's, it respawns at its partner after 3 s for 10 crystals: take()); if the team cannot pay that (pool 0) or
   its partner is already down, the game's own game over (br_down_ends), on every console at the same step. The hit player is the one whose update is running (0x0602A306 points P1's word at it). */
void hook_death(long scene)
{
    int seat = P1_OBJ == P2_OBJ;

    if (G.vs_on && scene == SCENE_OVER)     /* Versus: a hit with no crystals is a hit (counted), never a game over */
        return;

    if (!S.armed || G.seat < 0 || scene != SCENE_OVER || br_down_ends(&G.team, G.down[!seat])) {
        G.over = S.armed && scene == SCENE_OVER;
        scene_call(scene);
        return;
    }
    G.down[seat] = 1;
}

/* The L+R teleport: the seat's player to its partner, as the game's own (debug) one does (0x0601E5C2). */
static void teleport(int seat)
{
    int i;
    unsigned long me = seat ? P2_OBJ : P1_OBJ, to = seat ? P1_OBJ : P2_OBJ;

    if (G8(0) != SCENE_PLAY || me < 0x06000000 || me >= 0x06100000 || to < 0x06000000 || to >= 0x06100000)
        return;
    W32(me + 0x30) = W32(to + 0x30);
    W32(me + 0x34) = W32(to + 0x34);
    W32(me + 0x38) = W32(to + 0x38);
    *(volatile unsigned char *)(W32(me + 4) + 1) = 0;
    if (G.cam_on) {                         /* its camera lands behind it: the partner's, the same on every console */
        for (i = 0; i < CAM_BYTES; i++)
            cam_img[seat][i] = cam_img[!seat][i];
        cam_leave();                        /* what hook_cam compares the game's writes against */
    }
}

/* A seat's ranger drops in at its partner's drop point, as the round's intro drops P1 (its state byte 0x0B, the
   update's landing 0x0C, 0x0D after it). */
static void drop_in(int seat)
{
    unsigned long me = seat ? P2_OBJ : P1_OBJ, to = seat ? P1_OBJ : P2_OBJ;

    if (me < 0x06000000 || me >= 0x06100000 || to < 0x06000000 || to >= 0x06100000)
        return;
    W32(me + 0x30) = W32(to + 0x30);
    W32(me + 0x34) = W32(to + 0x34);
    W32(me + 0x38) = W32(to + 0x38);
    *(volatile unsigned char *)(W32(me + 4) + 1) = ST_DROP;
}

/* P2 joins: the round's intro (each round program's, e.g. PRG11 0x0607AC40/0x0607AC66) takes P1 alone from the
   wait 0x1D to the drop-in 0x0B at its drop point; in one player the partner is never in the field (no game path
   ends P2's wait: the write watch, FFC1F=02 included). P2 drops in with P1 at its drop point; a round whose intro
   has no drop-in joins P2 at P1 once P1 has landed.
   In Mission 1 P2 comes beside P1 after its drop-in too: it stops where the intro (PRG11 0x0607AF10) shuts the door by
   its own count, and a jump inside the door went to the roof. Beside, for behind P1 the door is between P2 and its
   camera. P1 faces along z there, the room is 256 units wide, a ranger 32. The other round with a drop-in (PRG43)
   stays as it was: nothing is known of a door there. */
#define ROUND      G8(0x14)                         /* 00: Mission 1's first */
#define BESIDE     (40UL << 16)
static void __attribute__((noinline)) join_p2(void)
{
    if (STATE(P2_OBJ) == ST_WAIT && STATE(P1_OBJ) == ST_DROP) {
        drop_in(1);
        G.walk = ROUND == 0;
    } else if (br_p1_landed(STATE(P1_OBJ))) {
        unsigned long me = P2_OBJ, to = P1_OBJ;

        teleport(1);
        if (G.walk && me - 0x06000000 < 0x100000 && to - 0x06000000 < 0x100000)     /* teleport's own check */
            W32(me + 0x30) = W32(to + 0x30) - BESIDE;
        G.walk = 0;
    }
}

/* The area warps (22 + 2 calls from the area triggers' scripts, r8 = the action's three words): the game moves P1 and,
   in one player, the camera (by P1's move); its two-player mode (FFC1F == 2, never set here) puts P2 at P1 instead of
   moving the camera. In a session both: P2 (not down) comes along to P1's new place, and each camera's copy moves by
   its own player's move (the stock's camera write lands in the agreed copy only, which cam_merge would not take). */
static unsigned long warp_p[2][3] __attribute__((section(".savetail")));
void warp_before(void)
{
    unsigned long p[2] = {P1_OBJ, P2_OBJ};
    int s, i;

    for (s = 0; s < 2; s++)
        for (i = 0; i < 3; i++)
            warp_p[s][i] = p[s] >= 0x06000000 && p[s] < 0x06100000 ? W32(p[s] + 0x30 + 4 * i) : 0;
}

static void cam_shift(unsigned char *cam, const long *d)
{
    int i;

    for (i = 0; i < 3; i++) {
        ((unsigned long *)cam)[0x30 / 4 + i] += d[i];             /* the camera object's position */
        ((unsigned long *)(cam + CAM_GBR))[i] += d[i];             /* GBR+0xB0-0xBB: its copies */
    }
}

void warp_after(void)
{
    unsigned long p1 = P1_OBJ, p2 = P2_OBJ;
    long d1[3], d2[3];
    int i;

    if (!S.armed || G.seat < 0 || p1 < 0x06000000 || p1 >= 0x06100000)
        return;
    if (!G.down[1] && p2 >= 0x06000000 && p2 < 0x06100000 && p2 != p1)
        for (i = 0; i < 3; i++)
            W32(p2 + 0x30 + 4 * i) = W32(p1 + 0x30 + 4 * i);
    for (i = 0; i < 3; i++) {
        d1[i] = (long)(W32(p1 + 0x30 + 4 * i) - warp_p[0][i]);
        d2[i] = p2 >= 0x06000000 && p2 < 0x06100000 ? (long)(W32(p2 + 0x30 + 4 * i) - warp_p[1][i]) : 0;
    }
    if (G.cam_on) {
        cam_shift(cam_img[0], d1);
        cam_shift(cam_img[1], d2);
    }
}

/* The warps' heads: warp_before, the stock's first words (r2 = P1, r3 = the camera's pointer), the stock from its next
   word, warp_after; r0-r7 as the stock left them, r8 advanced by it. */
#define WARP_THUNK(name, resume)     __asm__(".text\n.global _" name "\n_" name ":\n"             "  sts.l pr,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n  mov.l 1f,r2\n  mov.l @r2,r2\n  mov.l 3f,r3\n"             "  mov.l 4f,r0\n  jsr @r0\n  nop\n"             "  mov.l r0,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n"             "  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n  mov.l 5f,r0\n  jsr @r0\n  nop\n"             "  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n  mov.l @r15+,r4\n  mov.l @r15+,r3\n"             "  mov.l @r15+,r2\n  mov.l @r15+,r1\n  mov.l @r15+,r0\n  lds.l @r15+,pr\n  rts\n  nop\n"             "  .align 2\n1: .long 0x060FB064\n2: .long _warp_before\n3: .long 0x060FB09C\n"             "4: .long " resume "\n5: .long _warp_after\n")
WARP_THUNK("warp_a", "0x0601684C");
WARP_THUNK("warp_b", "0x060168FA");

/* The lift's rider: the stock ride carries P1 (the one player). In a session the player nearer the lift rides: when
   P2 is nearer (P2 boarded alone), P1 comes to P2's place first (and P1's camera copy by the same move), then the
   stock ride carries P1 and warp_after brings P2 along, so both ride. Distances by |dx| + |dy| + |dz| in whole units
   (no multiply). */
void lift_before(unsigned long lift)
{
    unsigned long p1 = P1_OBJ, p2 = P2_OBJ;
    long d1 = 0, d2 = 0, d[3], a, i;

    if (S.armed && G.seat >= 0 && !G.down[1] && p1 >= 0x06000000 && p1 < 0x06100000 && p2 >= 0x06000000 &&
        p2 < 0x06100000 && p2 != p1) {
        for (i = 0; i < 3; i++) {
            a = (long)(W32(p1 + 0x30 + 4 * i) - W32(lift + 0x30 + 4 * i)) >> 16;
            d1 += a < 0 ? -a : a;
            a = (long)(W32(p2 + 0x30 + 4 * i) - W32(lift + 0x30 + 4 * i)) >> 16;
            d2 += a < 0 ? -a : a;
        }
        if (d2 < d1) {
            for (i = 0; i < 3; i++) {
                d[i] = (long)(W32(p2 + 0x30 + 4 * i) - W32(p1 + 0x30 + 4 * i));
                W32(p1 + 0x30 + 4 * i) = W32(p2 + 0x30 + 4 * i);
            }
            if (G.cam_on)
                cam_shift(cam_img[0], d);
        }
    }
    warp_before();
}

/* The lift (0x0603A92C, a door of kind 3 at its ride step, through its state table's word 0x0603B298): it moves
   itself, P1 and the camera object by a step each call, and at its last step changes the round (Mission 1's lift to
   round 02). In a session the nearer player rides and the other comes along (lift_before, then warp_after: P2 at
   P1's place, each camera copy by its own player's move); r0-r7 as the stock leaves them. */
__asm__(".text\n.global _lift_a\n_lift_a:\n"
        "  sts.l pr,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n"
        "  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  mov r1,r4\n"
        "  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n  mov.l @r15+,r4\n  mov.l @r15+,r3\n"
        "  mov.l @r15+,r2\n  mov.l @r15+,r1\n  mov.l 4f,r0\n  jsr @r0\n  nop\n"
        "  mov.l r0,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n"
        "  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n  mov.l 5f,r0\n  jsr @r0\n  nop\n"
        "  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n  mov.l @r15+,r4\n  mov.l @r15+,r3\n"
        "  mov.l @r15+,r2\n  mov.l @r15+,r1\n  mov.l @r15+,r0\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _lift_before\n4: .long 0x0603A92C\n5: .long _warp_after\n");

/* A console (type 0x4F's family, handler 0x0603AA60; its state by obj+1 through the table 0x0603B1E0): state 0 marks
   the toucher's byte +14 (its B is the console's, not its own action, which then also clears its control block's
   copy: 0x0602AEB8) and state 1 opens it for the toucher (bo[]: its heading and state; the touch test tries P2 first)
   on P1's B edge GBR+0x5E; states 2, 3 and 10 (0x0603AF34, 0x0603B17C, 0x0603B070) walk P1 to it and give P1 its
   control back, and clear P1's byte. In a session: with P2 in reach (the touch test's 64-unit sphere) state 1 runs
   with P1's and P2's pad words exchanged (P2's B edge at GBR+0x5E); the player nearer the console when the walk starts
   (state 2) is the one walked (P2: P1's and P2's objects and pad words swapped around the stock state, as cam_swap
   does); both players' bytes clear when nobody touches it (1 -> 0) and at state 10. Offline, the stock. */
static const unsigned long con_stock[4] = {0x0603AD34, 0x0603AF34, 0x0603B17C, 0x0603B070};
unsigned long con_p2 __attribute__((section(".savetail")));     /* the console whose walk is P2's */

/* A player's squared distance to the console in whole units, 1 << 20 past 64 units on an axis (out of reach). */
static __attribute__((noinline)) long con_dist(unsigned long obj, unsigned long p)
{
    long d, n = 0;
    int i;

    for (i = 0; i < 3; i++) {
        d = (long)(W32(p + 0x30 + 4 * i) - W32(obj + 0x30 + 4 * i)) >> 16;
        if (d <= -64 || d >= 64)
            return 1 << 20;
        n += d * d;
    }
    return n;
}

static __attribute__((noinline)) void con_words(void)
{
    unsigned long w = G32(0x5C);

    G32(0x5C) = G32(0x60);
    G32(0x60) = w;
}

void hook_con(unsigned long obj)
{
    volatile unsigned char *st = (volatile unsigned char *)(obj + 1);
    unsigned int s = *st;
    unsigned long p1 = P1_OBJ, p2 = P2_OBJ;
    int two = near_on && p2 >> 20 == 0x060 && p2 != p1, swap, words;

    if (s == 2)
        con_p2 = two && !G.down[1] && con_dist(obj, p2) < con_dist(obj, p1) ? obj : 0;
    swap = s != 1 && two && con_p2 == obj;
    words = s == 1 && two && con_dist(obj, p2) < 64 * 64;
    if (swap)
        cam_swap();
    if (words)
        con_words();
    cam_call(con_stock[s == 1 ? 0 : s == 2 ? 1 : s == 3 ? 2 : 3], obj);
    if (words)
        con_words();
    if (swap)
        cam_swap();
    if (two && ((s == 1 && *st == 0) || s == 10))
        *(volatile unsigned char *)(p1 + 14) = *(volatile unsigned char *)(p2 + 14) = 0;
}

/* The console's states through con_entry (r1 = the console): hook_con, r1 kept; the states clobber the rest. */
__asm__(".text\n.global _con_entry\n_con_entry:\n"
        "  sts.l pr,@-r15\n  mov.l r1,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n  mov.l 1f,r0\n  jsr @r0\n"
        "  mov r1,r4\n  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r1\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long _hook_con\n");

/* A door's box test of P1 (0x0603C192: r2 the player, r4-r6 the point, r7-r9 the half sizes; r0 0 inside, -1 not),
   called through the open test's literal 0x0603B434 for the doors of its second kind: in a session (near_on) P2 is
   tested too when P1 is not inside, from the same inputs. */
__asm__(".text\n.global _box_either\n_box_either:\n"
        "  sts.l pr,@-r15\n  mov.l r9,@-r15\n  mov.l r8,@-r15\n  mov.l r7,@-r15\n  mov.l r6,@-r15\n"
        "  mov.l r5,@-r15\n  mov.l r4,@-r15\n  mov.l 1f,r0\n  jsr @r0\n  nop\n"
        "  cmp/pz r0\n  bt 9f\n  mov.l 2f,r3\n  mov.b @r3,r3\n  tst r3,r3\n  bt 9f\n"
        "  mov.l 3f,r2\n  mov.l @r2,r2\n  mov.l 4f,r3\n  mov.l @r3,r3\n  cmp/eq r2,r3\n  bt 9f\n"
        "  mov.l @r15,r4\n  mov.l @(4,r15),r5\n  mov.l @(8,r15),r6\n  mov.l @(12,r15),r7\n  mov.l @(16,r15),r8\n"
        "  mov.l @(20,r15),r9\n  mov.l 1f,r0\n  jsr @r0\n  nop\n"
        "9: add #24,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long 0x0603C192\n2: .long _near_on\n3: .long 0x060FB068\n4: .long 0x060FB064\n");

/* The team's rules at each step in play: one crystal pool (both players' counts), a downed seat's respawn at its
   partner after BR_RESPAWN_STEPS with the penalty. Outside play nobody is down. */
__attribute__((noinline)) static void team(void)
{
    unsigned int g0, g1, p2;
    int s, r;

    if (G.vs_on)                            /* Versus: the arena's own two-player set-up, no team rules */
        return;

    if (G8(0) != SCENE_PLAY || G.over) {
        if (G8(0) != SCENE_PLAY)
            G.over = G.walk = 0;
        G.down[0] = G.down[1] = 0;
        G.team.down_steps[0] = G.team.down_steps[1] = 0;
        G.team.pool = CRYSTALS(STATS_P1);
        return;
    }
    /* Two players for the game's own two-player tests (GBR+0x18, which the Versus arena's set-up 0x0601D868 sets and
       every round's set-up clears): the touch test 0x060199EE (86 calls: crystals, doors, pickups) tries P2 too, the
       area triggers 0x06016BAC and the area window 0x06018620 take both players. */
    G8(0x18) = 1;
    p2 = CRYSTALS(STATS_P2V) != G.team.pool ? CRYSTALS(STATS_P2V) : CRYSTALS(STATS_P2);
    G.team.pool = (unsigned short)(br_pool_sync(G.team.pool, CRYSTALS(STATS_P1), p2, &g0, &g1) - g0 - g1);
    br_collect(&G.team, 0, g0);
    br_collect(&G.team, 1, g1);
    r = br_step(&G.team, G.down[0], G.down[1]);
    if (r != BR_OVER)
        for (s = 0; s < 2; s++)
            if (r & 1 << s) {
                G.down[s] = 0;
                teleport(s);
            }
    CRYSTALS(STATS_P1) = CRYSTALS(STATS_P2) = CRYSTALS(STATS_P2V) = G.team.pool;
    if (G.walk || STATE(P2_OBJ) == ST_WAIT)
        join_p2();
}

#ifdef HARNESS
/* The rig's test hit (MB+0x170 = seat + 1): the game's own hurt 0x0602FD94 (22 callers: fire, enemies) with one
   point of damage on that seat's ranger, P1's word pointing at it as the game's two-player update does. */
extern void hurt_call(void);
__asm__(".text\n.global _hurt_call\n_hurt_call:\n"
        "  sts.l pr,@-r15\n  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n"
        "  mov.l r12,@-r15\n  mov.l r13,@-r15\n  mov.l r14,@-r15\n  mov #1,r8\n  mov.l 1f,r0\n  jsr @r0\n  nop\n"
        "  mov.l @r15+,r14\n  mov.l @r15+,r13\n  mov.l @r15+,r12\n  mov.l @r15+,r11\n  mov.l @r15+,r10\n"
        "  mov.l @r15+,r9\n  mov.l @r15+,r8\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long 0x0602FD94\n");

static void test_hit(void)
{
    unsigned long p1 = P1_OBJ;
    int seat = LS_MBP[0x170] - 1;

    LS_MBP[0x170] = 0;
    if (seat < 0 || seat > 1 || G8(0) != SCENE_PLAY)
        return;
    if (seat)
        P1_OBJ = P2_OBJ;
    hurt_call();
    P1_OBJ = p1;
}

/* The rig's movie (MB+0x171 = the movie + 1): Mission 1's end as its round program does it (PRG13 0x060786D8:
   round 05, the voice calls, Mission 2's load next, the movie, the scene change to 0x0F). */
static void test_movie(void)
{
    int m = LS_MBP[0x171];

    if (!m || G8(0) != SCENE_PLAY)
        return;
    LS_MBP[0x171] = 0;
    G8(0x15) = 5;
    cam_call(0x0604BD88, 0);
    cam_call(0x0604BDB8, 0);
    G8(1) = 0x0A;
    *(volatile unsigned char *)0x060FFF94 = (unsigned char)(m - 1);
    scene_call(SCENE_MOV1);
}
/* The rig's scene change (MB+0x172 = the scene + 1, MB+0x173 the next scene + 1 or 0): the game's own 0x0601E246 at
   a step, as the scene's own code calls it (the game's two-player setup, scene 0x18, from the title). */
static void test_scene(void)
{
    int sc = LS_MBP[0x172], nx = LS_MBP[0x173];

    if (!sc)
        return;
    LS_MBP[0x172] = LS_MBP[0x173] = 0;
    if (nx)
        G8(1) = (unsigned char)(nx - 1);
    scene_call(sc - 1);
}
#define TEST_HIT() do { test_hit(); test_movie(); test_scene(); } while (0)
#else
#define TEST_HIT()
#endif

/* ---- the session's save (patches/common/lssave.h; NOTES.md, The host's save) ----
   The switchboard leaves the host's BRANGERS_ON (the disc's own save: mkbr.py renames 0.BIN's B_RANGERS__) at
   SAVE_FROM (mkdisc --save BRANGERS_ON:060FE000:740, as Blast Chamber's); the game's entry clears 0x060DC000-0x060FFFFF after hook_boot, so hook_boot stages it in the top of
   the map's polygon pool (rebuilt only in play) and the first BUP init (the boot's check, before the title) moves it
   to its home, 0x060F8800-0x060F8F6B (zero and unwritten from the clear through every phase measured). In a session
   every console's BUP calls see one internal device with that save alone, and a write also goes to the host's own
   backup RAM. */
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)
#define SAVE_FROM     0x060FE000
#define SAVE_STAGE    0x060CF000
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x060F8800
#define LS_SAVE_MAX  0x740                          /* the game's one file (0x060079CA: 0x740 bytes) */
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"
_Static_assert(LS_SAVE_AT + sizeof(struct ls_save) <= 0x060F8F70, "the save fits 0x060F8800-0x060F8F6F (hook.ld .savetail)");

extern const unsigned long bup_fake[11];

/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to ls_bup as a fifth argument (Blast
   Chamber's). */
__asm__(".text\n"
        "_bup_e0: rts\n mov #0,r0\n"
        "_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n_bup_e5: bra 1f\n mov #5,r0\n"
        "_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _ls_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n");

unsigned long hook_bup_tbl __attribute__((section(".savetail")));  /* the game's literal for 0x06000354 points here: set by every init */

/* In place of BUP_Init: the staged save to its home once, the BIOS's own init (its table serves the host's
   write-back), then the session's table or the BIOS's. */
static void hook_bup_init(long lib, long work, long cfg)
{
    if (!G.save_in) {
        ls_save_copy((volatile unsigned char *)LS_SAVE_AT, (const volatile unsigned char *)SAVE_STAGE,
                     (int)sizeof(struct ls_save));
        G.save_in = 1;
    }
    BIOS_BUP_INIT(lib, work, cfg);
    hook_bup_tbl = LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;
}

const unsigned long hook_bup_init_ptr = (unsigned long)hook_bup_init;

/* ---- Versus (the user's rule, br_vs.h: count hits, the first to 3 wins, the winner shown on both consoles, then
   both to MODE SELECT, still in the session; the game's own timer does nothing, as in the game) ---- */

/* In place of the hurt's first words (0x0602FD94, entered with *0x060FB064 the player being hurt, as the game's
   two-player update points it): a Versus hit on that seat, unless the stock returns at once (the player already
   hurt: state 0x11/0x12, or a scene change under way); then the stock. */
void vs_hurt(void)
{
    unsigned long p = P1_OBJ;
    volatile unsigned char *c;

    if (!G.vs_on || p < 0x06000000 || p >= 0x06100000)
        return;
    c = (volatile unsigned char *)W32(p + 4);
    if (c[1] == 0x11 || c[1] == 0x12 || G8(0x49))
        return;
    G.vs_hit[c[2] & 0x80 ? 1 : 0] = 1;
}

#define HURT_THUNK(name, resume) \
    __asm__(".text\n.global _" name "\n_" name ":\n" \
            "  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n" \
            "  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n" \
            "  mov.l 1f,r0\n  jsr @r0\n  nop\n" \
            "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n" \
            "  mov.l @r15+,r4\n  mov.l @r15+,r3\n  mov.l @r15+,r2\n  mov.l @r15+,r1\n  mov.l @r15+,r0\n  lds.l @r15+,pr\n" \
            "  mov.l 2f,r4\n  mov.l @r4,r4\n  mov.l @(4,r4),r14\n  mov.l 3f,r0\n  jmp @r0\n  nop\n" \
            "  .align 2\n1: .long _vs_hurt\n2: .long 0x060FB064\n3: .long " resume "\n")
HURT_THUNK("hurt_hook", "0x0602FD9A");
HURT_THUNK("hurt_hook2", "0x06030002");

/* The game's text print 0x0600F87C (r4 the column, r5 the row, r2 the text: 0xFF a new line, 0xFE its end; the
   debug screens' and the game over's, 24 callers), r8-r14 kept for the C caller. */
extern void print_call(long x, long y, const char *t);
__asm__(".text\n.global _print_call\n_print_call:\n"
        "  sts.l pr,@-r15\n  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n"
        "  mov.l r12,@-r15\n  mov.l r13,@-r15\n  mov.l r14,@-r15\n  mov r6,r2\n  mov.l 1f,r0\n  jsr @r0\n  nop\n"
        "  mov.l @r15+,r14\n  mov.l @r15+,r13\n  mov.l @r15+,r12\n  mov.l @r15+,r11\n  mov.l @r15+,r10\n"
        "  mov.l @r15+,r9\n  mov.l @r15+,r8\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long 0x0600F87C\n");

/* The game has no winner's text (0 of WIN/LOSE/VICTORY over 0.BIN and the 15 overlays): the hook's, in the game's
   own print and font, where its game over prints. */
static const char vs_text[2][20] = {"PLAYER 1 WINS!\xFE", "PLAYER 2 WINS!\xFE"};
#define VS_COL 13
#define VS_ROW 12

/* VS MODE on MODE SELECT (PRGTTL's task 0x06079F80): the game keeps two rows hidden, index 3 SUB-GAME (scene 0x16)
   and index 4 VS MODE (scene 0x18, the game's own two-player path), with their art; its init caps the cursor at 1-3
   (by MAIL and SUB-GAME being open) and clears both rows. In a session VS MODE is the next row after the last open
   one (br_vs_row): index 4 as the game has it, else that row's scene and art made VS MODE's (with MAIL closed, MAIL's
   row: no closed row is shown, one Down is one row); it is drawn as the game draws a row (0x0607AF48: a map of w x h
   cells from the title's image, 64 bytes a line, plus the row's attribute), then the cap moves to it. The menu reads
   seat 0's (P1's) words, as every title screen does. */
#define VS_TASK     0x06079F80
#define VS_SCENES   0x0607A288      /* index -> scene: 05 13 14 16 18 */
#define VS_ROWS_N   0x0607A1C8      /* index -> {VDP2 map, title image map, w, h, attribute}, 16 bytes: plain */
#define VS_ROWS_H   0x0607A218      /* ... highlighted */
#define VS_ART_N    (VS_ROWS_N + 16 * 4 + 4)   /* VS MODE's art: 0x002005D8 */
#define VS_ART_H    (VS_ROWS_H + 16 * 4 + 4)   /* ... 0x0021D3F0 */

__attribute__((noinline)) static unsigned long ttl_task(unsigned long handler)
{
    unsigned long n = W32(0x060FFFA8);
    int k;

    for (k = 0; k < 64 && n >= 0x06000000 && n < 0x06100000; k++, n = W32(n))
        if (W32(n + 12) == handler)
            return n;
    return 0;
}

__attribute__((noinline)) static void row_draw(unsigned long e)
{
    volatile unsigned long *dst = (volatile unsigned long *)W32(e), *src = (volatile unsigned long *)W32(e + 4);
    unsigned long a = W32(e + 12), v;
    int w = W16(e + 8), h = W16(e + 10), x;

    a |= a << 16;
    for (; h > 0; h--, dst += 16, src += 16)
        for (x = 0; x < w; x++)
            if ((v = src[x]) != 0)
                dst[x] = v + a;
}

/* A row's w x h cells cleared on both planes (the task draws row 0 on the second too, 0x800 on), as the init clears
   rows 3 and 4: the closed MAIL the title drew goes before VS MODE takes its row. */
__attribute__((noinline)) static void row_clear(unsigned long e)
{
    volatile unsigned long *dst = (volatile unsigned long *)W32(e);
    int w = W16(e + 8), h = W16(e + 10), x;

    for (; h > 0; h--, dst += 16)
        for (x = 0; x < w; x++)
            dst[x] = dst[x + 0x200] = 0;
}

__attribute__((noinline)) static void vs_menu(void)
{
    unsigned long t, d;
    int idx;

    if (!OVL_TTL || !(t = ttl_task(VS_TASK))) {
        G.vs_menu_task = 0;                         /* the next MODE SELECT (a new task) gets its row again */
        return;
    }
    d = t + 16;                                     /* the task's data: the cap, the cursor, the last row drawn */
    if (t == G.vs_menu_task)
        return;
    G.vs_menu_task = t;
    idx = br_vs_row(*(volatile unsigned char *)d);
    if (idx < 0 || W32(VS_ART_N) != 0x002005D8 || W32(VS_ART_H) != 0x0021D3F0 ||
        *(volatile unsigned char *)(VS_SCENES + 4) != 0x18)
        return;                                     /* not the retail title as checked: left as it is */
    if (idx < 4) {
        *(volatile unsigned char *)(VS_SCENES + idx) = 0x18;
        W32(VS_ROWS_N + 16 * idx + 4) = W32(VS_ART_N);
        W32(VS_ROWS_H + 16 * idx + 4) = W32(VS_ART_H);
        W32(VS_ROWS_N + 16 * idx + 12) = W32(VS_ROWS_N + 16 * 4 + 12);
        W32(VS_ROWS_H + 16 * idx + 12) = W32(VS_ROWS_H + 16 * 4 + 12);
        row_clear(VS_ROWS_N + 16 * idx);
    }
    row_draw((*(volatile unsigned char *)(d + 1) == idx ? VS_ROWS_N : VS_ROWS_H) + 16 * idx);
    if (*(volatile unsigned char *)(d + 1) > idx)
        *(volatile unsigned char *)(d + 1) = (unsigned char)idx;
    *(volatile unsigned char *)(d) = (unsigned char)idx;
}

/* The camera's mode 0 in a session (cam_box_a: the stock play camera 0x06024350, then this, before its dispatcher
   copies the position to the camera block and builds the view matrix): in the arena each camera copy stays inside the
   map (br_vs.h), so it never goes under the floor, where the free-spot search has no cells (NOTES.md, Versus: the
   play camera leaves the arena map; Bo's Up look-up, the first cause, is gone: NO_TILT). */
void vs_cam_box(unsigned long obj)
{
    long p[3];
    int i;

    if (!G.vs_on)
        return;
    for (i = 0; i < 3; i++)
        p[i] = (long)W32(obj + 0x30 + 4 * i);
    br_vs_box(p, G16(0x32), G16(0x34), G16(0x36));
    for (i = 0; i < 3; i++)
        W32(obj + 0x30 + 4 * i) = p[i];
}

/* r1 = the camera object; r1-r7, MACH and MACL as the stock mode leaves them for its dispatcher. */
__asm__(".text\n.global _cam_box_a\n_cam_box_a:\n"
        "  sts.l pr,@-r15\n  mov.l 1f,r0\n  jsr @r0\n  nop\n"
        "  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n  mov.l r5,@-r15\n"
        "  mov.l r6,@-r15\n  mov.l r7,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n"
        "  mov.l 2f,r0\n  jsr @r0\n  mov r1,r4\n"
        "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n"
        "  mov.l @r15+,r4\n  mov.l @r15+,r3\n  mov.l @r15+,r2\n  mov.l @r15+,r1\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long 0x06024350\n2: .long _vs_cam_box\n");

/* Each step in play: the arena's match. Its first step starts it; each later one counts the step's hits; the winner
   is printed on every console while it is shown; then every console goes to MODE SELECT at the same run, in the
   session (the game's own return scene; the cursor the game stored at VS MODE's select, 0x0607A14C, stays: a rematch
   starts on VS MODE). */
__attribute__((noinline)) static void versus(void)
{
    int r;

    if (G8(0) != SCENE_PLAY || G8(0x1F) != 2 || G8(0x15) != 4) {
        G.vs_on = 0;
        return;
    }
    if (!G.vs_on) {
        br_vs_new(&G.vs);
        G.vs_on = 1;
        G.vs_hit[0] = G.vs_hit[1] = 0;
        return;
    }
    r = br_vs_step(&G.vs, G.vs_hit[0], G.vs_hit[1]);
    G.vs_hit[0] = G.vs_hit[1] = 0;
    if (r == BR_VS_SHOWING)
        print_call(VS_COL, VS_ROW, vs_text[br_vs_winner(&G.vs)]);
    else if (r == BR_VS_MENU)
        scene_call(SCENE_MENU);
}

/* ---- the session ---- */

/* Round 13's debris emitters (PRG43 0x0607C302, 0x0607C350, 0x0607C3A0) emit r7 + 8 pieces a frame with r7 left over
   from the previous object's handler (a crystal's draw: each console's own view and draw-job timing), so the two
   consoles' bursts split (Missions 1-4 seat pair, run 8,578: 34 pieces on one, 12 on the other). In a session each
   emits its whole script (34 or 36 pieces) in its first frame on every console: mov #127,r7. Checked at every wait
   while PRG43 is in (its emit routine's literal), since the overlay loads afresh. */
static const patch16 debris16[] = {
    {0x0607C310, 0x7708, 0xE77F}, {0x0607C35E, 0x7708, 0xE77F}, {0x0607C3AE, 0x7708, 0xE77F},
};
static void hold_debris(void)
{
    if (W32(0x0607C340) == 0x0607C47C && W16(debris16[0].addr) == debris16[0].stock)
        (void)apply16(debris16, 3, 1);
}

static void disarm(void)
{
    if (S.armed) {
        apply32(sess32, NS32, 0);
        apply16(sess16, NS16, 0);
        if (OVL_MOV)
            apply16(mov16, NMOV, 0);
        if (OVL_TTL)
            apply16(ttl16, NTTL, 0);
        if (W32(0x0607C340) == 0x0607C47C)
            apply16(debris16, 3, 0);
    }
    S.armed = 0;
    S.seats = 0;
}

static void arm(void)
{
    int i;

    if (apply32(sess32, NS32, 1) || apply16(sess16, NS16, 1)) {
        G.bad = 0xFFFFFFFF;
        S.seats = 0;
        return;
    }
    G.nonce = br_nonce(G32(0x228) * 0x9E3779B1UL ^ RNG_STATE);
    G.seat = -1;
    G.probe = BR_PROBE_RUNS;
    for (i = 0; i < 2; i++)
        G.pads.held[i] = G.pads.lr[i] = G.down[i] = G.ana[i] = 0;
    RNG_STATE = G.seed;
    W32(RNG2) = W32(RNG2 + 4) = 0;              /* the second generator starts over (0x06008A96 seeds itself) */
    RNG3 = G.seed ^ 0x075BCD15;
    rtc();
    G32(0x0C) = G32(0x228) = G32(0x30C) = 0;    /* the frame count too: each console booted in its own time */
    view_live();
    ls_arm();
}

/* The run's bundle becomes the game's pads (the probe's runs: none), the RNG steps once, the field counts move by the
   frame's fields, and the L+R teleport fires. */
static void take(void)
{
    unsigned int w[2];
    int s, fire[2];

    w[0] = ls_pad_of(0);
    w[1] = ls_pad_of(1);
    for (s = 0; s < 2; s++)
        G.vflag[s] = w[s] >= BR_WIRE_ABSENT || G.probe || G.drain ? BR_VOICE_ANY : (unsigned char)(w[s] >> 16 & BR_VOICE_BITS);
    for (s = 0; s < 2; s++)
        G.vpos[s] = w[s] >= BR_WIRE_ABSENT || G.probe || G.drain ? BR_VOICE_ANY : (unsigned char)(w[s] >> 16 & 6);
    /* The probe: each console's nonce goes up until it finds its seat in a bundle (every console in the same bundle:
       the nonces went up from the same run); the nonces already on their way arrive for the helper's delay after it,
       so the game sees 0 until this console's own seat carries no nonce (the same run on every console). */
    if (G.probe) {
        if (G.seat < 0)
            G.seat = (signed char)br_probe_seat(G.nonce, w[0], w[1]);
        if (G.seat >= 0 || !--G.probe) {
            if (G.seat < 0)
                G.seat = 0;                 /* never found: P1's view (the simulation is the same either way) */
            G.probe = 0;                        /* found: the nonce stops going up */
            G.drain = BR_DRAIN_RUNS;
        }
        w[0] = w[1] = 0;
    } else if (G.drain && w[G.seat] == br_up(G.nonce, 0)) {
        G.drain--;
        w[0] = w[1] = 0;
    } else {
        G.drain = 0;
    }
    for (s = 0; s < 2; s++) {
        fire[s] = br_pad_step(&G.pads, s, br_game(w[s]), &G.held[s], &G.edge[s]);
        G.ana[s] = (unsigned char)br_axes(G.down[s] ? 0 : w[s], &G.ax[s], &G.ay[s]);
        if (G.down[s])                      /* a downed ranger does nothing until it respawns (its stick centred) */
            G.held[s] = G.edge[s] = 0;
    }
    feed();
    vs_menu();
    versus();
    team();
    TEST_HIT();
    for (s = 0; s < 2; s++)
        if (fire[s])
            teleport(s);
    CALL(0x06024334)();
    G32(0x228) += G8(2) + 1;
    G32(0x30C) += G8(2) + 1;
    if (!G.in_movie) {
        LS_SNAP();
    }
    S.run++;
}

static void step(void)
{
    long st = voice_stat(VOICE);
    int playing = VOICE && st != 0 && st != 5;

    if (playing && !G.playing)              /* a line started in the frame before: the same step on every console */
        G.voice++;
    G.playing = (unsigned char)playing;
    G.passed = (unsigned char)(voice_pos(0x4000) != 0);
    S.local = G.probe ? br_up(G.nonce, 0) : br_up((unsigned short)(br_wire(G.local) | br_voice_bits(G.voice, !playing) |
                                                                   (G.passed ? BR_VOICE_POS : 0)), G.stick);
    ls_next();
    if (!S.seats) {
        disarm();
        return;
    }
    if (!G.cam_ran)                         /* no camera object this frame: the game's own camera for the view */
        view_live();
    G.cam_ran = 0;
    take();
}

/* ---- movies (NOTES.md, Movies) ----
   The scene loop calls the movie's frame 0x06078120 again at once whenever no new picture is ready (1-252 calls a
   field, measured), so a call is no frame. In a session: at most one run a field, only when its bundle is in (never
   a wait), so the movie plays at each console's own pace; the run's word reaches one call (either seat's Start skips
   on every console at that run); the frame count moves by the run; and a console whose movie is over steps on with
   SYNC up until the run whose bundle says every seat's is, so every console leaves it at one run. The frame writes
   r8-r10 and saves none (0x06078156, 0x0607816C, 0x06078174): it is called through cam_call, which keeps them. */
static void movie_take(void)
{
    take();
    G.held[0] = G.edge[0] = br_movie_word(G.edge[0], G.edge[1]);
    G.held[1] = G.edge[1] = 0;
    feed();
    G32(0x0C)++;
}

void hook_movie(void)
{
    unsigned int w0, w1;

    if (S.seats && !S.armed)                /* the boot intro: the session starts at its first frame */
        arm();
    if (!S.armed) {
        cam_call(MOV_FRAME, 0);
        return;
    }
    if (OVL_MOV && W16(MOV_FC_ADD) == 0x7001)
        apply16(mov16, NMOV, 1);
    G.in_movie = 1;
    if (G.mfield != G.mrun) {
        G.mrun = G.mfield;
        ls_poll();
        if (G.offered != S.run + 1) {
            S.local = G.probe ? br_up(G.nonce, 0) : br_up(br_wire(G.local), G.stick);
            ls_offer();
            G.offered = S.run + 1;
        }
        if (ls_ask(G.mfield))               /* a lost bundle is asked for; the byte's wrap asks once more, no harm */
            movie_take();
    }
    cam_call(MOV_FRAME, 0);
    G.held[0] = G.edge[0] = 0;              /* the press reached one call: the next spins see none */
    feed();
    if (G8(0) != SCENE_MOV2) {              /* this console's movie is over (its teardown set the next scene) */
        do {
            S.local = LS_PAD_SYNC;
            ls_next();
            if (!S.seats)
                break;
            w0 = ls_pad_of(0);
            w1 = ls_pad_of(1);
            take();
            G32(0x0C)++;
        } while (S.seats && !br_movie_over(w0, w1));
        if (!S.seats)
            disarm();
    }
    G.in_movie = 0;
}

/* The title's attract (movie or demo) never starts in a session: its idle timers' expiry is skipped (the title
   overlay is loaded afresh each time, so this is checked at every wait). */
static void hold_attract(void)
{
    if (OVL_TTL && W16(ttl16[0].addr) == ttl16[0].stock)
        apply16(ttl16, NTTL, 1);
}

static int in(const unsigned long *t, int n, unsigned long r)
{
    int i;

    for (i = 0; i < n; i++)
        if (t[i] == r)
            return 1;
    return 0;
}

/* 0: a load's or an unknown caller's wait (no step); 1: a step; 2: a step that may arm (the title's). */
static int site(unsigned long ret)
{
    if (in(sites_main, sizeof sites_main / 4, ret))
        return 1;
    if (ret >= 0x06078000 && ret < 0x060A0000) {
        if (OVL[0] == 0x06078040 && OVL[1] == 0x060780FC && in(sites_ttl, 3, ret))
            return 2;
        if (OVL[0] == 0x06078200 && OVL[1] == 0x06078008 && in(sites_ship, 2, ret))
            return 1;
        if (OVL[0] == 0x06078004 && ret == SITE_STF)
            return 1;
    }
    if (ret != 0x060085D8 && ret != 0x060085DE && ret != 0x06008650 && ret != 0x06008656 && ret != 0x0601CBDE)
        G.unknown++;
    return 0;
}

/* The frame wait (0x060068A4, entered through its own head): the stock wait and its tail, then a step for a frame
   loop's wait (the tail first: a step past VBlank-Out before it leaves VDP1's V-blank erase on, a black screen top). */
void hook_wait(unsigned long ret)
{
    int k;

    G8(0x4A) = 0xFF;
    SCUIM((short)0xDFFC, 0);
    while ((signed char)G8(3) >= 0)
        ;
    /* the stock tail's own instructions (0x060068DE-0x060068EC), by GBR as the stock wait uses it after this call */
    __asm__ volatile("mov #0,r0\n  mov.w r0,@(146,gbr)\n  mov.b @(2,gbr),r0\n  mov.b r0,@(3,gbr)\n"
                     "  mov #0,r0\n  mov.b r0,@(35,gbr)\n  mov.b r0,@(74,gbr)" : : : "r0", "memory");
    if (S.seats) {
        k = site(ret);
        if (k == 2 && !S.armed)
            arm();
        if (k && S.armed)
            step();
        if (S.armed) {
            hold_attract();
            hold_debris();
        }
    }
}

/* ---- boot ---- */

extern unsigned long hbss_start[], hbss_end[], bss_start[], bss_end[], body_lma[], cold[], cold_end[], cold_lma[], slow[], slow_end[],
    slow_lma[], text2[], text2_end[], text2_lma[], hcode[], hcode_end[], hcode_lma[];

/* One section from past 0.BIN's end (the body's load addresses start at body_lma) to its home. */
#define BOOT_COPY(sec)     for (to = sec, from = (unsigned long *)(0x06004000 + GAME_SIZE + ((unsigned long)sec##_lma -                                                                         (unsigned long)body_lma)); to < sec##_end; )         *to++ = *from++

/* In place of the IP's jsr to the game (BRIP.BIN, the IP tail): the resident hook from past 0.BIN's end to its home,
   its bss zeroed, START's seed taken, every patch checked then applied; then the game. */
__attribute__((section(".boot"))) void hook_boot(void)
{
    unsigned long *from, *to;

    for (to = (unsigned long *)SAVE_STAGE, from = (unsigned long *)SAVE_FROM;
         to < (unsigned long *)(SAVE_STAGE + sizeof(struct ls_save)); )
        *to++ = *from++;
    BOOT_COPY(cold);
    BOOT_COPY(slow);
    BOOT_COPY(text2);
    BOOT_COPY(hcode);
    for (to = hbss_start; to < hbss_end; )
        *to++ = 0;
    for (to = bss_start; to < bss_end; )
        *to++ = 0;
    br_igr_keep((const volatile unsigned int *)BR_IGR_STUB, igr_parts);    /* before the game's first load */
#ifdef CANARY
    {                               /* candidate home ranges, an address pattern from before the game's first load
                                       (probe/canarycheck.py reads it back from rig dumps) */
#define CANARY_FILL(lo, hi) for (to = (unsigned long *)(lo); to < (unsigned long *)(hi); to++)             *to = ((unsigned long)to * 0x9E3779B1UL) ^ 0x5AC3
        CANARY_FILL(0x060EE900, 0x060F0000);
        CANARY_FILL(0x060F8800, 0x060F9000);
        CANARY_FILL(0x0029DC20, 0x0029F000);
        CANARY_FILL(0x002FF200, 0x00300000);
    }
#endif
    G.seat = -1;
    if (ls_take_seed(MAILBOX[1]))
        G.seed = MAILBOX[0];
    MAILBOX[0] = MAILBOX[1] = 0;            /* a warm reset must not find it again */
    if (!S.seats || ((struct ls_save *)SAVE_STAGE)->len > LS_SAVE_MAX)
        ((struct ls_save *)SAVE_STAGE)->magic = 0;
    if (apply16(bo, NBO, 1) || apply16(touch16, NTOUCH, 1) || apply32(lits, NLITS, 1))
        G.bad = 1;
    CALL(GAME_ENTRY)();
}

/* ---- entries the game calls with its own conventions ---- */

/* The touch test's hurt (touch16): r4 the toucher, r0 the stock hurt (0x0602FD94 or 0x0602FFFC), r1 and r8 its inputs.
   P1's word is the toucher for the hurt, as the game's two-player update points it (0x0602A306), then back; r2 and
   r14 are scratch (every site writes both before its next read of them). In the tail (hook.ld). */
__asm__(".section .text.hurt_touch,\"ax\"\n.global _hurt_touch\n_hurt_touch:\n"
        "  sts.l pr,@-r15\n  mov.l 1f,r14\n  mov.l @r14,r2\n  mov.l r2,@-r15\n  mov.l r14,@-r15\n"
        "  jsr @r0\n  mov.l r4,@r14\n  mov.l @r15+,r14\n  mov.l @r15+,r2\n  lds.l @r15+,pr\n"
        "  rts\n  mov.l r2,@r14\n"
        "  .align 2\n1: .long 0x060FB064\n.previous\n");

/* The frame wait: the stock head pushed r0 and jumped here; everything else is saved as the stock wait does (GBR is
   left at the game's, as it sets it), and r0 comes back in the delay slot. */
__asm__(".text\n.global _hook_wait_entry\n_hook_wait_entry:\n"
        "  sts.l pr,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n"
        "  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n"
        "  mov.l 1f,r0\n  ldc r0,gbr\n  sts pr,r4\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n"
        "  mov.l @r15+,r4\n  mov.l @r15+,r3\n  mov.l @r15+,r2\n  mov.l @r15+,r1\n  lds.l @r15+,pr\n"
        "  rts\n  mov.l @r15+,r0\n"
        "  .align 2\n1: .long 0x060FFC00\n2: .long _hook_wait\n");

/* An object's handler (r1 = the object): the C function runs the stock handler through cam_call; every register the
   caller sees afterwards is the last stock pass's (cam_call keeps them), MACH, MACL and GBR as on entry. */
#define OBJ_ENTRY(name, fn) \
    __asm__(".text\n.global _" name "\n_" name ":\n" \
            "  sts.l pr,@-r15\n  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n" \
            "  mov.l r12,@-r15\n  mov.l r13,@-r15\n  mov.l r14,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n" \
            "  stc.l gbr,@-r15\n  mov r1,r4\n  mov.l 1f,r0\n  jsr @r0\n  nop\n" \
            "  ldc.l @r15+,gbr\n  lds.l @r15+,macl\n  lds.l @r15+,mach\n  add #28,r15\n  lds.l @r15+,pr\n" \
            "  mov.l 2f,r0\n  mov.l @(4,r0),r1\n  mov.l @(8,r0),r2\n  mov.l @(12,r0),r3\n  mov.l @(16,r0),r4\n" \
            "  mov.l @(20,r0),r5\n  mov.l @(24,r0),r6\n  mov.l @(28,r0),r7\n  mov.l @(32,r0),r8\n" \
            "  mov.l @(36,r0),r9\n  mov.l @(40,r0),r10\n  mov.l @(44,r0),r11\n  mov.l @(48,r0),r12\n" \
            "  mov.l @(52,r0),r13\n  mov.l @(56,r0),r14\n  rts\n  mov.l @r0,r0\n" \
            "  .align 2\n1: .long _" fn "\n2: .long _cam_regs\n")
OBJ_ENTRY("hook_cam_entry", "hook_cam");
OBJ_ENTRY("hook_player_entry", "hook_player");
OBJ_ENTRY("hook_fall_entry", "hook_fall");
OBJ_ENTRY("hook_box_entry", "hook_box");
OBJ_ENTRY("hook_rescue_entry", "hook_rescue");

/* A stock pass: r1 = the object, the caller's r8-r14, MACH, MACL and GBR kept for it; every register the pass left is
   copied to cam_regs. */
__asm__(".text\n.global _cam_call\n_cam_call:\n"
        "  sts.l pr,@-r15\n  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n"
        "  mov.l r12,@-r15\n  mov.l r13,@-r15\n  mov.l r14,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n"
        "  stc.l gbr,@-r15\n  mov r5,r1\n  jsr @r4\n  mov r4,r0\n"
        "  mov.l r0,@-r15\n  mov.l 1f,r0\n  mov.l r1,@(4,r0)\n  mov.l r2,@(8,r0)\n  mov.l r3,@(12,r0)\n"
        "  mov.l r4,@(16,r0)\n  mov.l r5,@(20,r0)\n  mov.l r6,@(24,r0)\n  mov.l r7,@(28,r0)\n  mov.l r8,@(32,r0)\n"
        "  mov.l r9,@(36,r0)\n  mov.l r10,@(40,r0)\n  mov.l r11,@(44,r0)\n  mov.l r12,@(48,r0)\n"
        "  mov.l r13,@(52,r0)\n  mov.l r14,@(56,r0)\n  mov.l @r15+,r1\n  mov.l r1,@r0\n"
        "  ldc.l @r15+,gbr\n  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r14\n  mov.l @r15+,r13\n"
        "  mov.l @r15+,r12\n  mov.l @r15+,r11\n  mov.l @r15+,r10\n  mov.l @r15+,r9\n  mov.l @r15+,r8\n"
        "  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long _cam_regs\n");

/* The map renderer's polygon pool (0x06037690) has no bound: a camera close to the level's geometry (a teleport, P2's
   own camera) ran it past 0x060CF800 (NOTES.md, Code space). Each bump site jumps here: the stock instructions it
   replaced, then the entry is added below the hook's home, past that in POOL_MORE, past that skipped as a hidden one is. */
#define POOL_CAP "0x060D03E8"       /* every build: 810 entries (NOTES.md, The pool cap) */
/* A full pool goes on here: 212 entries more. The game reads an entry only through the link that leads to it, and fills the
   pool again for every frame it draws; the movies' buffer owns these bytes when no map is drawn (NOTES.md, The pool's second area). */
#define POOL_MORE "0x0029DC20"
#define POOL_MORE_END "0x0029F000"
#define HBSS_AT "0x060D0400"        /* .hbss: Aether's stub part, lsnet's S, small state; then .hcode */
__asm__(".global _hbss_at\n.set _hbss_at, " HBSS_AT "\n");    /* hook.ld places .hbss there */
#ifdef HARNESS
/* The rig's measure of the pool (HARNESS only): the entries this fill of the pool wanted, drawn or refused, at MB+0x174 and
   the most any fill wanted at MB+0x178. A fill starts at the pool's first entry; the address alone stops at the cap. */
#define POOL_COUNT "  mov.l r11,@-r15\n  mov.l r10,@-r15\n  mov.l 6f,r12\n  mov.l 8f,r11\n  mov.l @r12,r10\n" \
                   "  cmp/eq r11,r9\n  bf 7f\n  mov #0,r10\n7: add #1,r10\n  mov.l r10,@r12\n  mov.l @(4,r12),r11\n" \
                   "  cmp/hi r11,r10\n  bf 9f\n  mov.l r10,@(4,r12)\n9: mov.l @r15+,r10\n  mov.l @r15+,r11\n"
#define POOL_COUNT_LIT "6: .long 0x26001574\n8: .long 0x060CB800\n"
#else
#define POOL_COUNT ""
#define POOL_COUNT_LIT ""
#endif
#define POOL_THUNK(name, back, skip) \
    __asm__(".text\n.global _" name "\n_" name ":\n" \
            "  mov.l 1f,r8\n  swap.w r3,r0\n  shlr2 r0\n  and #0xfc,r0\n  mov.l @(r0,r8),r7\n" \
            "  mov.l @(0x34,r15),r9\n  mov.l r12,@-r15\n" POOL_COUNT "  mov.l 22f,r12\n  cmp/eq r12,r9\n  bt 5f\n" \
            "  mov.l 2f,r12\n  cmp/hi r12,r9\n  bt 20f\n21: mov.l 3f,r12\n  jmp @r12\n  mov.l @r15+,r12\n" \
            "20: mov.l 23f,r9\n  bra 21b\n  nop\n5: mov.l 4f,r12\n  jmp @r12\n  mov.l @r15+,r12\n" \
            "  .align 2\n1: .long 0x060CB700\n2: .long " POOL_CAP "\n3: .long " back "\n4: .long " skip "\n" \
            "22: .long " POOL_MORE_END "\n23: .long " POOL_MORE "\n" POOL_COUNT_LIT)
POOL_THUNK("pool_a", "0x0603787C", "0x0603789E");
POOL_THUNK("pool_b", "0x060379C2", "0x060379E4");

/* The game over's call (jsr from 0x0602FF30, r7 = the scene): r1-r7, PR, MACH and MACL kept as the scene change keeps
   them for its caller (0x0602FF34 branches on to the frame's end). */
__asm__(".text\n.global _hook_death_entry\n_hook_death_entry:\n"
        "  sts.l pr,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n"
        "  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n"
        "  mov r7,r4\n  mov.l 1f,r0\n  jsr @r0\n  nop\n"
        "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n"
        "  mov.l @r15+,r4\n  mov.l @r15+,r3\n  mov.l @r15+,r2\n  mov.l @r15+,r1\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long _hook_death\n");

/* The game's scene change with r7 = scene (r8-r14 kept for the C caller). */
__asm__(".text\n.global _scene_call\n_scene_call:\n"
        "  sts.l pr,@-r15\n  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n"
        "  mov.l r12,@-r15\n  mov.l r13,@-r15\n  mov.l r14,@-r15\n  mov r4,r7\n  mov.l 1f,r0\n  jsr @r0\n  nop\n"
        "  mov.l @r15+,r14\n  mov.l @r15+,r13\n  mov.l @r15+,r12\n  mov.l @r15+,r11\n  mov.l @r15+,r10\n"
        "  mov.l @r15+,r9\n  mov.l @r15+,r8\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long 0x0601E246\n");

/* The mission end's stash (0x0601E41C/0x0601E43C: 2,048 longs 0x06080000 <-> 0x002FE000) covers the hook's session
   tables and cold code (hook.ld: _keep to _cold_end), which run between the two (rtc each field, the leaves, the save
   at results): the hook's bytes are saved in _stash before the game's copy and put back after it, the game's own
   bytes in their place in this home until the copy back (the same swap the other way, then the hook's bytes again).
   Interrupts masked throughout (hook_parse runs in VBlank-In); only r0, r2, r3, r7 change, as in the stock loops. */
__asm__(".text\n.global _stash_out_a\n_stash_out_a:\n"
        "  sts.l pr,@-r15\n  stc.l sr,@-r15\n  mov.l r1,@-r15\n  stc sr,r0\n  or #0xF0,r0\n  ldc r0,sr\n"
        "  bsr st_keep\n  nop\n  bsr st_copy\n  nop\n"                     /* the hook's bytes -> _stash */
        "  mov.l 3f,r2\n  mov.l 4f,r3\n  mov.w 5f,r7\n  bsr st_copy\n  nop\n"     /* the game's copy */
        "  bsr st_keep\n  nop\n  bsr st_swap\n  nop\n"                     /* the hook's back, the game's -> _stash */
        "  mov.l @r15+,r1\n  ldc.l @r15+,sr\n  lds.l @r15+,pr\n  rts\n  nop\n"
        ".global _stash_back_a\n_stash_back_a:\n"
        "  sts.l pr,@-r15\n  stc.l sr,@-r15\n  mov.l r1,@-r15\n  stc sr,r0\n  or #0xF0,r0\n  ldc r0,sr\n"
        "  bsr st_keep\n  nop\n  bsr st_swap\n  nop\n"                     /* the game's back, the hook's -> _stash */
        "  mov.l 4f,r2\n  mov.l 3f,r3\n  mov.w 5f,r7\n  bsr st_copy\n  nop\n"     /* the game's copy back */
        "  bsr st_keep\n  nop\n  mov r3,r2\n  mov.l 1f,r3\n  bsr st_copy\n  nop\n"  /* the hook's bytes back */
        "  mov.l @r15+,r1\n  ldc.l @r15+,sr\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "st_keep:\n  mov.l 1f,r2\n  mov.l 2f,r3\n  mov.l 6f,r7\n  sub r2,r7\n  rts\n  shlr2 r7\n"
        "st_copy:\n  mov.l @r2+,r0\n  mov.l r0,@r3\n  dt r7\n  bf.s st_copy\n  add #4,r3\n  rts\n  nop\n"
        "st_swap:\n  mov.l @r2,r0\n  mov.l @r3,r1\n  mov.l r1,@r2\n  mov.l r0,@r3\n  add #4,r2\n  dt r7\n"
        "  bf.s st_swap\n  add #4,r3\n  rts\n  nop\n"
        "5: .word 0x0800\n  .align 2\n1: .long _keep\n2: .long _stash\n3: .long 0x06080000\n4: .long 0x002FE000\n"
        "6: .long _cold_end\n");

/* VBlank-In's RNG call in a session: ++vb.quiet, and from VB_WAIT on hook_vbl(r15). In play this is all that runs (NOTES.md,
   The freeze report: its cost). */
__asm__(".text\n.global _hook_vbl_entry\n_hook_vbl_entry:\n  mov.l 2f,r1\n  mov.w @r1,r0\n  add #1,r0\n"
        "  mov.w r0,@r1\n  extu.w r0,r0\n  mov #" VB_STR(VB_WAIT) ",r1\n  cmp/hs r1,r0\n  bt 3f\n  rts\n  nop\n"
        "3: mov.l 1f,r0\n  jmp @r0\n  mov r15,r4\n  .align 2\n1: .long _hook_vbl\n2: .long _vb\n");

unsigned long cam_regs[15] __attribute__((section(".savetail")));
