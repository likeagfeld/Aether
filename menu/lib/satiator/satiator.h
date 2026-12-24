/*  Copyright 2020 James Wah

    This file is in the public domain.
*/

#ifndef _SATIATOR_H
#define _SATIATOR_H

#include <stdint.h>

#define C_SEEK_SET  0
#define C_SEEK_CUR  1
#define C_SEEK_END  2

// CD image descriptor
typedef struct {
    uint32_t start;             // FAD
    uint32_t length;            // sectors

    uint32_t file_offset;       // byte offset within file where segment data starts
    uint32_t filename_offset;   // byte offset within descfile where filename is. zero for no data

    uint16_t flags;             // future proofing
    uint16_t secsize;           // 2048 or 2352

    uint8_t track;              // 1-99 for disc tracks.
    uint8_t index;              // typically 0 for pregap, 1 for track, others not used. track MSF counts backwards in pregap
    uint8_t q_mode;             // typically 0x41 (data) or 0x01 (audio)

} __attribute__((packed)) seg_desc_t;

// Satiator cart descriptor header, version 1
// This is written somewhere on a top slot Flash cart (eg. Action Replay) on a 0x100 byte boundary
// All offsets are relative to the start of this header
typedef struct {
    uint8_t signature[12];  // ASCII: "SatiatorCart"
    int32_t header_version; // 1 for this struct
    uint8_t version_str[32];// ASCII

    // Jumping to this address should be equivalent to booting the cart directly
    void (*bootcode)(void);

    void (*install_soft_reset_hook)(void);
} __attribute__((packed)) satiator_cart_header_t;


// XXX fatfs bits {{{
/* File access control and file status flags (FIL.flag) */

#define	FA_READ				0x01
#define	FA_OPEN_EXISTING	0x00

#define	FA_WRITE			0x02
#define	FA_CREATE_NEW		0x04
#define	FA_CREATE_ALWAYS	0x08
#define	FA_OPEN_ALWAYS		0x10

/* File attribute bits for directory entry */

#define AM_RDO  0x01    /* Read only */
#define AM_HID  0x02    /* Hidden */
#define AM_SYS  0x04    /* System */
#define AM_VOL  0x08    /* Volume label */
#define AM_LFN  0x0F    /* LFN entry */
#define AM_DIR  0x10    /* Directory */
#define AM_ARC  0x20    /* Archive */
#define AM_MASK 0x3F    /* Mask of defined bits */

typedef enum {
	FR_OK = 0,				/* (0) Succeeded */
	FR_DISK_ERR,			/* (1) A hard error occurred in the low level disk I/O layer */
	FR_INT_ERR,				/* (2) Assertion failed */
	FR_NOT_READY,			/* (3) The physical drive cannot work */
	FR_NO_FILE,				/* (4) Could not find the file */
	FR_NO_PATH,				/* (5) Could not find the path */
	FR_INVALID_NAME,		/* (6) The path name format is invalid */
	FR_DENIED,				/* (7) Access denied due to prohibited access or directory full */
	FR_EXIST,				/* (8) Access denied due to prohibited access */
	FR_INVALID_OBJECT,		/* (9) The file/directory object is invalid */
	FR_WRITE_PROTECTED,		/* (10) The physical drive is write protected */
	FR_INVALID_DRIVE,		/* (11) The logical drive number is invalid */
	FR_NOT_ENABLED,			/* (12) The volume has no work area */
	FR_NO_FILESYSTEM,		/* (13) There is no valid FAT volume */
	FR_MKFS_ABORTED,		/* (14) The f_mkfs() aborted due to any parameter error */
	FR_TIMEOUT,				/* (15) Could not get a grant to access the volume within defined period */
	FR_LOCKED,				/* (16) The operation is rejected according to the file sharing policy */
	FR_NOT_ENOUGH_CORE,		/* (17) LFN working buffer could not be allocated */
	FR_TOO_MANY_OPEN_FILES,	/* (18) Number of open files > _FS_SHARE */
	FR_INVALID_PARAMETER	/* (19) Given parameter is invalid */
} FRESULT;
// }}}

// API
typedef struct {
    uint32_t size;
    uint16_t date, time;
    uint8_t attrib;
    char name[];
} __attribute__((packed)) s_stat_t;

enum satiator_mode {
    s_cdrom = 0,
    s_api,
    s_unknown = 0xff,
};

int s_open(const char *filename, int flags);
int s_close(int fd);
int s_seek(int fd, int offset, int whence);
int s_read(int fd, void *buf, int len);
int s_write(int fd, const void *buf, int len);
int s_sync(int fd);
int s_truncate(int fd);
int s_stat(const char *filename, s_stat_t *stat, int statsize);
int s_rename(const char *old, const char *new);
int s_mkdir(const char *filename);
int s_unlink(const char *filename);
int s_opendir(const char *filename);
int s_chdir(const char *filename);
int s_getcwd(char *filename, int buflen);
int s_settime(uint32_t fattime);
int s_emulate(const char *filename);
int s_mode(enum satiator_mode mode);
int s_get_fw_version(char *buf, int buflen);
int s_get_bootloader_version(uint32_t *version);
int s_get_serial_number(uint32_t *serial);
int s_get_sd_latency(uint16_t latency_us[], int *errors, int count);
int s_format_sd_card(int flags);
int s_reset_to_satiator(void);

// See if there is a cartridge in the top slot providing Satiator services
satiator_cart_header_t *s_find_cartridge(void);

#define S_MAXBUF    2048

#define S_BOOT_NO_AUTOLOAD  0x2f9862ac

/* menu controller ruling, not upstream -- see UPSTREAM.md "Local changes": exec_cmd's HIRQ wait is
 * now bounded (satiator.c), so a boot with no Satiator or a hung SD card returns this instead of hanging
 * forever. -20 sits just past FRESULT's own declared range (-1..-19); get_check_stat's status-byte errors
 * (-(sat_result[0]>>8), i.e. -1..-255) are a *separate* value space already used for the Satiator's own
 * protocol-level error reports, so -20 is unverified, not proven collision-free, against that byte --
 * accepted since every call site that can hang is also the one that now returns this value directly from
 * exec_cmd, not from the status byte. menu/app/sd.h's OM_SD_TIMEOUT is this value after om_sd_err()'s
 * -100+fr mapping (-120). */
#define SAT_ETIMEDOUT  (-20)

/* the iteration cap itself (satiator.c's exec_cmd/buffer_xfer). Declared here, not file-static in
 * satiator.c, so menu/host-tests/test_sattimeout.c can assert an exact, non-hardcoded poll count against
 * whatever this is currently tuned to, instead of a literal that would silently drift out of sync.
 * UNVERIFIED, from no measurement (docs/spikes/S3-sdspeed.md's sd_latency_us/sd_latency_errors fields are
 * still "(fill in)" -- no measured Satiator HIRQ round-trip exists yet). Arithmetic, per-poll cost
 * UNVERIFIED (a CD-block register read over the A-bus plus a branch, not a bare register access -- "a
 * few cycles" is a guess, not measured): at 1 cycle/poll, 20,000,000 / 28.6 MHz is 0.70 s. The clock
 * figure is tagged unverified, from `Saturn_Overview.txt:459` ("32-bit RISC Chip 28.6MHz / 26.8",
 * NTSC/PAL) and `SH7604_Hardware.txt:609,1568` ("one instruction/state (35 ns/instruction at 28.7 MHz
 * operation)") -- the two local docs round it slightly differently (28.6 vs 28.7); either way, at a more
 * realistic few-cycles-per-poll this is multiple seconds for ONE timed-out exec_cmd call, which is still
 * "seconds, not milliseconds" per the controller ruling, just not sub-second. Several call sites hang
 * independently before the menu gives up (ignored buffer_write return -- fixed in UPSTREAM.md's "fix
 * round 1"; before that fix, the worst-case time to the fatal screen was several times this single-call
 * figure). S3's measured SD/HIRQ timings should size this precisely. */
#define SAT_HIRQ_WAIT_CAP  20000000u

/* hardware 2026-11-27 (HANG in exec_cmd's CMOK wait on a close and on a write_buffer, SAROO card): what every exec_cmd
 * did, for the hang watchdog's SAT row (menu/app/hang.c): ok counts completed commands, tmo timed-out ones (each
 * SAT_HIRQ_WAIT_CAP polls, a data phase's DRDY wait included), tmo_cmd the CR1 word of the last timeout, max_polls/max_cmd the longest
 * wait that completed and its CR1 word. busy (hardware 2026-11-27, a 477 GB card holding one command ~2.5 s): the CR1
 * word of the command whose wait is running now, 0 once it answered -- the V-blank hook reads it (stall.h), so a wait
 * is the card's time, not a hang. A timeout leaves it set until the next answer (so the time after it still shows as
 * stuck); the data phase's DRDY wait does not set it. Local change (UPSTREAM.md). */
typedef struct { uint32_t busy, ok, tmo, max_polls; uint16_t tmo_cmd, max_cmd; } s_diag_t;   /* busy first: @Rn stores */
extern volatile s_diag_t s_diag;
/* live test 2026-12-03 (online, the card stalled on a path upload, three ~28 s timeouts): the last S_CMDLOG_N commands
 * issued, newest at [at] -- each CR1 word and, for a buffer upload (c_write_buffer: the path before an open, stat,
 * chdir, opendir or emulate; a write's data), its last 7 bytes (a path's file name), printable ones only, recorded
 * before the command's waits (2026-12-22: an upload never answered showed no path) -- and the
 * files open now and
 * at most since boot (s_open answered, s_close sent). The hang watchdog shows them (menu/app/hang.c). Local change
 * (UPSTREAM.md). */
#define S_CMDLOG_N 16
typedef struct { uint16_t cmd[S_CMDLOG_N]; char path[S_CMDLOG_N][8]; uint8_t at, open, open_max; } s_cmdlog_t;
extern volatile s_cmdlog_t s_cmdlog;

/* 0.2 local change (UPSTREAM.md; the launcher's full-speed eye, menu/launcher/lgread.h): while it is set, exec_cmd's two
 * HIRQ waits (CMOK, then the caller's bit) call it every SAT_WAIT_POLLS (256) polls with the HIRQ register and the bit the
 * wait is for, so a caller can work in the time the CPU only waits for the card. It must issue no Satiator command and
 * return soon after (*hirq & bit) is set. NULL (the default, the menu): one load and a branch every SAT_WAIT_POLLS
 * polls. The poll cap SAT_HIRQ_WAIT_CAP still counts polls, so a wait's wall-clock cap grows by the hook's time. */
extern void (*s_wait_fn)(volatile uint16_t *hirq, uint16_t bit);
#define SAT_WAIT_POLLS 256u

#endif // _SATIATOR_H
