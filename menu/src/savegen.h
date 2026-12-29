/* menu/src/savegen.h -- which set of a game's saves on the card is the current one. BSD-3-Clause. */
#ifndef OM_SAVEGEN_H
#define OM_SAVEGEN_H
#include <stdint.h>

#define OM_GEN_MAX   99999u
#define OM_GEN_DONE  "DONE.TXT"
#define OM_GEN_SUFFIX 12u                 /* "/Gsss/Gnnnnn" */

typedef struct { uint32_t al[64]; uint32_t st[(300 + 4) / 4]; } om_gen_scr;

/* out = d + "/G<g / 100>/G<g>" (g >= 1); out holds strlen(d) + OM_GEN_SUFFIX + 1 */
void om_gen_dir(char *out, const char *d, uint32_t g);
/* out = d + "/G<sss>" of generation g's shard */
void om_gen_shard(char *out, const char *d, uint32_t g);
/* "G" + digits (3: a shard, 5: a generation) -> its number, else -1 */
int om_gen_num(const char *name, uint32_t digits);
int om_gen_cur(const char *d, char *out, uint32_t *g, om_gen_scr *s);
/* the highest generation number of d present, complete or not (0 = none) */
int om_gen_max(const char *d, uint32_t *max, om_gen_scr *s);
#endif
