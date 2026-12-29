/* menu/app/launch.h -- the launch's steps in the menu. BSD-3-Clause. */
#ifndef OM_LAUNCH_H
#define OM_LAUNCH_H
#include <stdint.h>
#include "handoff.h"
typedef struct { uint8_t *hdr; uint8_t *body; uint32_t body_cap; om_handoff *handoff; } om_launch_bufs;
typedef struct { int clobbered; uint32_t body_size; } om_launch_info;
typedef struct { int fd; uint32_t size, hdr_got, done, crc, at; om_lnch_info inf; } om_launch_ld;   /* at: sd.h om_sd_read_seq */
int om_launch_split(const char *path, char dir[260], char image[260]);
/* o carries the resolved loader and the per-game options (handoff.h om_launch_opts); NULL is refused. */
int om_launch_begin(const char *path, uint8_t area, uint32_t flags, const om_launch_opts *o, const om_launch_bufs *b,
                    om_launch_info *li);
int om_launch_open(om_launch_ld *ld, const om_launch_bufs *b, om_launch_info *li);
int om_launch_read(om_launch_ld *ld, const om_launch_bufs *b, om_launch_info *li, uint32_t chunk);   /* >0 more */
void om_launch_abort(om_launch_ld *ld);
int om_launch_prepare(const char *path, uint8_t area, uint32_t flags, const om_launch_opts *o, const om_launch_bufs *b,
                      om_launch_info *li);
void om_launch_jump(void);
#endif
