
/* Otherwise unmodified from satiator-menu@75bf6e5 disc_format/. */

extern char *cdparse_error_string;
int image2desc(const char *infile, const char *outfile);

int cue2desc(const char *cue_file, const char *desc_file);
void cdparse_set_error(const char *fmt, ...);
