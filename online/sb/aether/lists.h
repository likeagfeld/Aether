/* aether/lists.h - two command lists, each with its lookup tables (SB_TWO_LISTS): a page is written into the list VDP1
 * does not read, then shown by one 16-bit write. Included by screen.c once.
 * Slot 0 is the clip, or the END while nothing shows; slot 1 the local coordinates, its link the list that is up. */

#define LIST_SLOT(l) ((l) ? 1024u : 2u)              /* both end below the library's tables (0x10000) */
#define LIST_SLOTS   1022u                           /* the END included */
#define LUT_AT       (LUT_BASE + s_list * LUT_MAX * 32u)
#define CMD_MAX      (LIST_SLOT(s_list) + LIST_SLOTS - 1u)
#define LOCAL_JUMP   0x100Au                         /* jump assign (ST-013-R3, Jump Mode) */
#define V1           ((volatile uint16_t*)VDP1_VRAM)
#define VBLANK()     (R16(0x25F80004u) & 8u)

static uint8_t s_list;                               /* the list written last */
static uint8_t s_new;                                /* V-blanks to count until a frame change has surely passed since */
static uint8_t s_new_vb;                             /* ... the switch, made in a V-blank */
static uint8_t s_due;                                /* V-blanks until the new page's first picture is on the screen */
static struct { uint32_t dot_bg, dot_y; uint8_t full, out; } s_next;     /* what changes then */
#define DOT_BG s_next.dot_bg
#define DOT_Y  s_next.dot_y

static void dots(uint32_t t);
#define ONCE static __attribute__((noinline))        /* called from every page: one copy */

/* Slots 0 and 1 as the library's header has them, with nothing shown. */
ONCE void head_closed(void)
{
    saturn_vdp1_hw_cmd_t c;
    memset(&c, 0, sizeof(c));
    c.ctrl = SATURN_VDP1_HW_CMD_END;
    c.xc = 320 - 1;
    c.yc = 224 - 1;
    saturn_vdp1_hw_write_cmd(V1, 0, &c);
    c.ctrl = SATURN_VDP1_HW_CMD_LOCAL;
    c.xc = c.yc = 0;
    saturn_vdp1_hw_write_cmd(V1, 1, &c);
}

static void lists_init(void)
{
    s_list = s_new = s_due = 0;
    head_closed();
}

static void switched(void)
{
    s_new_vb = VBLANK() != 0;                        /* read after the write: set, the next frame change has it */
    s_new = 2;
}

/* Takes the other list once VDP1 cannot read it: a frame change since the switch, then that draw's end. */
ONCE void list_open(void)
{
    uint32_t n = 0;
    if (s_new) {
        while (s_new == 2 && !s_new_vb && !VBLANK() && ++n < 400000u) {}
        while (VBLANK() && ++n < 800000u) {}
        s_new = 0;
    }
    for (n = 0; !(VDP1_EDSR & 2u) && ++n < 400000u;) {}
    s_list ^= 1u;
    s_slot = LIST_SLOT(s_list);
    s_luts = 0;
    if (!s_due) s_next.full = s_next.out = 0;
    s_next.dot_y = 0;
}

/* The new page's fade and dots, as its first picture comes up. */
ONCE void page_up(void)
{
    s_due = 0;
    if (s_next.full) { s_fade = 256u; s_fade_dir = 0; }
    else if (s_fade < 256u && s_fade_dir <= 0) s_fade_dir = 1;       /* up from black (or back from a fade-out) */
    if (s_next.out) { s_fade_dir = -1; s_hold = FADE_HOLD; }
    offset(s_fade);
    s_dot_bg = s_next.dot_bg;
    s_dot_y = s_next.dot_y;
    if (s_dot_y) dots(s_t);
}

/* Shows the list just written. full: at once at full brightness; else up from where the fade is. */
ONCE void list_show(int full)
{
    saturn_vdp1_hw_write_end(V1, s_slot);
    V1[17] = (uint16_t)(LIST_SLOT(s_list) * 4u);
    if (V1[0] == SATURN_VDP1_HW_CMD_END) {
        V1[16] = LOCAL_JUMP;
        V1[0] = SATURN_VDP1_HW_CMD_SYSCLIP;
    }
    switched();
    s_blank = 0;
    s_on = 1;
    if (!s_due || (full && !s_next.full)) s_due = 2;     /* pages in a row: the first one's time, but a list's light its own */
    if (full) s_next.full = 1;
    if (full || s_fade < 256u) s_next.out = 0;       /* a card at full brightness goes on fading out */
    if (!s_live) { page_up(); return; }
    if (!s_dot_y && s_next.dot_y) { s_dot_bg = s_next.dot_bg; dots(s_t); }     /* no dots are up to change */
}

/* A V-blank began. The second after the switch is the last one before the new page's first picture. */
static void list_field(void)
{
    if (s_new) s_new--;
    if (s_due && !--s_due) page_up();
}
