/* menu/app/artjob.h -- the incremental art loader for one highlighted item (spec §5.6, §7.4). Portable: reads
 * through sd.c, decodes into an om_art_out canvas; menu/ui/art.c copies the canvas into VDP1 VRAM. BSD-3-Clause. */
#ifndef OM_ARTJOB_H
#define OM_ARTJOB_H
#include <stdint.h>
#include "artpak.h"
#include "libidx.h"
#include "omlayout.h"
#include "tga.h"

#define OM_AJ_READS_PER_STEP 1   /* floor(8 ms / 8.2 ms) at 245 KB/s (user's card, FW163), at least 1 */
#define OM_AJ_SECTORS 3          /* from the disc: at most so many a step, those that have arrived */
#define OM_AJ_CD_WAIT 600        /* steps without a sector before the read is given up */
#define OM_HERO_PLACEHOLDER  0
#define OM_HERO_BOX          1
#define OM_HERO_PAK          2

typedef struct {
    uint16_t hero[OM_HERO_PIXELS] __attribute__((aligned(4)));
    uint8_t jp[OM_JP_CANVAS_W / 2 * OM_JP_CANVAS_H];
} om_art_out;

typedef struct {
    const om_artpak *art;
    uint8_t *stage;
    uint32_t stage_cap;
    int phase, fd;
    uint8_t own;                 /* fd is this job's BOX.TGA (closed with the job), else the shared ART.PAK */
    struct { uint32_t off, len, dst; uint8_t kind; } seg[3];   /* kind: 0 thumb, 1 hero, 2 JP title */
    uint32_t nseg, si, pos;
    uint16_t wait;
    uint8_t play;                /* the disc plays this job's sectors */
    uint32_t crc;                /* of what it brought */
    om_art_entry cover, jp;
    int want_jp;
    char key[17];
    uint8_t disc;
    char box[272];
    int hero_src, has_jp, err;
    uint8_t tall;
    const char *errmsg;
} om_artjob;

void om_artjob_start(om_artjob *j, const om_artpak *art, const om_lib_entry *e, const char *folder_path, uint8_t *stage, uint32_t cap);
int om_artjob_step(om_artjob *j, om_art_out *out, uint32_t max_reads);
void om_artjob_cancel(om_artjob *j);
void om_artjob_release(void);    /* before another reader of the card or the disc; a job from the disc starts its read again */
#endif
