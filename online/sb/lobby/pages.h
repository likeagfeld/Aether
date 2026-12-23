/* lobby/pages.h - aether/screen.c's part for the lobby disc (SB_LOBBY_DISC). Included by screen.c once. */

void screen_title(char* title, int size)
{
    char t[40];
    pretty(title, t, sizeof(t) < (size_t)size ? sizeof(t) : (size_t)size);
    strcpy(title, t);
}
