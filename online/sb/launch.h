/* launch.h - set up the machine state the game expects and enter the game. */

#ifndef LAUNCH_H
#define LAUNCH_H

#include <stdbool.h>
#include <stdint.h>

#define LIB_ADDR    0x06002F00u                /* a relay disc's library, its session record first */
#define LIB_TABLE   (LIB_ADDR + 0x80u)         /* the library's calls: those after the first, to a zero, stubbed */
/* A lockstep launch leaves the seed in a mailbox for the game's hook: this address unless the payload names another,
 * the session seed in the word before it. */
#define LOCAL_SEED  0x06005FFCu

/* The session record at LIB_ADDR (big-endian), read by a relay disc's library. */
#define REC_SIZE        0x80u
#define REC_SEED        0x00u
#define REC_GAME_ID     0x04u
#define REC_REDIAL      0x1Cu   /* the dial line's address; 0: this console answers */
#define REC_LOCAL_NAME  0x20u
#define REC_REMOTE_NAME 0x24u
#define REC_KIND        0x28u   /* 2: a network game */
#define REC_MASTER      0x29u
#define REC_HANG_UP     0x2Au   /* 1: hang up when the game exits */
#define REC_REDIALS     0x2Bu
#define REC_INIT        0x2Cu   /* the modem init line's address */
#define REC_NAMES       0x30u   /* both names, NUL-terminated, when they fit */

/* The launcher's table: its entry, a flag, its part at the end of the IP, and the player's words for a game that is not what the
 * adapter block was made for, which go back to the menu (launcher.c). */
#define LAUNCHER_SAYS 4u
#define LAUNCHER_LAST 8u
#define LAUNCHER_SORRY 12u
/* Where launch.c leaves the adapter block (p2file.h) for the launcher, behind it. */
#define LAUNCHER_FILE 0x00202000u

/* A file the launch puts in place: a copy in the payload (mem), else size bytes at lba on this disc; size 0: none. */
typedef struct {
    const uint8_t* mem;
    uint32_t lba, size;
} launch_file_t;

typedef struct {
    launch_file_t lib;                         /* to LIB_ADDR; none on a lockstep disc whose game never calls it */
    launch_file_t ip;                          /* the game's IP */
    launch_file_t launcher;                    /* to 0x00200000; none: ours (launcher.c) */
    uint32_t    game_id;
    uint32_t    seed;
    uint16_t    dir_fid;                       /* the game directory's root record number */
    uint8_t     track;
    bool        master;                        /* this machine dialled */
    const char* local_name;
    const char* remote_name;
    const char* redial_cmd;                    /* master: dial command, else NULL */
    const char* init_cmd;                      /* the role's modem init line */
    bool        keep_call;                     /* the game must not hang up on exit (a helper call) */
    bool        lockstep;                      /* no session record: a patched game talks to the helper */
    uint32_t    mailbox;                       /* lockstep: seed here, session_seed at mailbox - 4 */
    uint32_t    session_seed;
    uint32_t    save_addr;                     /* lockstep: the shared save block for the hook (0: none) */
    const uint8_t* save;                       /* BupDir then data, as bupraw_session passed them */
    int         save_len;                      /* 0: this session has no shared save */
    const void* loader_said;                   /* lockstep: loader.c's cd_said_t (0: none) */
    const void* cover_said;                    /* lockstep: cover.h's cover_said_t */
    void      (*gone)(void);                   /* takes our screen down, once nothing of ours is left to read */
    bool        save_own;                      /* the save is this console's own: the host's, which its game writes */
} launch_t;

/* The session record that lands at LIB_ADDR. */
void launch_record(const launch_t* p, uint8_t rec[REC_SIZE], uint32_t redial_addr, uint32_t init_addr);

/* cell (0x060002DC, the Reset button's hook) as a BIOS start leaves it, from the boot ROM's words; a ROM with another
 * start-up table: nothing written. */
#define RESET_HOOK      0x060002DCu
void launch_reset_hook(volatile uint32_t* cell, const volatile uint32_t* rom);

/* Must be called with the call online and no interrupt handler of ours installed. A file that cannot be read from the
 * disc calls *(0x0600026C) (Aether's guard when installed, else the BIOS's). */
void launch_game(const launch_t* p) __attribute__((noreturn));

#endif
