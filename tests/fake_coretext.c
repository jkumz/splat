/* A stand-in for CoreText, so that the macOS side of `typeset` can run on Linux, on HarfBuzz.
 *
 * It answers like CoreText where that differs from HarfBuzz: lengths in points at the size asked
 * for, places in UTF-16 units, every line cut into several runs, and places that need not run in
 * one direction. It ends the program when a call has a wrong object. Test only. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct hb_x hb_x;
uint32_t hb_unicode_script(hb_x *, uint32_t);
hb_x *hb_unicode_funcs_get_default(void);
typedef struct { uint32_t id, mask, cluster, a, b; } info;
typedef struct { int32_t ax, ay, x, y; uint32_t a; } place;
hb_x *hb_blob_create_from_file(const char *), *hb_face_create(hb_x *, unsigned);
hb_x *hb_font_create(hb_x *), *hb_buffer_create(void), *hb_draw_funcs_create(void);
void hb_font_set_scale(hb_x *, int, int), hb_buffer_destroy(hb_x *);
int hb_font_get_nominal_glyph(hb_x *, uint32_t, uint32_t *), hb_font_get_h_extents(hb_x *, int32_t *);
void hb_buffer_add_utf16(hb_x *, const uint16_t *, int, unsigned, int);
void hb_buffer_set_direction(hb_x *, int), hb_buffer_set_cluster_level(hb_x *, int);
void hb_buffer_set_script(hb_x *, uint32_t), hb_shape(hb_x *, hb_x *, void *, unsigned);
info *hb_buffer_get_glyph_infos(hb_x *, unsigned *);
place *hb_buffer_get_glyph_positions(hb_x *, unsigned *);
void hb_font_draw_glyph(hb_x *, uint32_t, hb_x *, void *);
void hb_draw_funcs_set_move_to_func(hb_x *, void *, void *, void *);
void hb_draw_funcs_set_line_to_func(hb_x *, void *, void *, void *);
void hb_draw_funcs_set_quadratic_to_func(hb_x *, void *, void *, void *);
void hb_draw_funcs_set_cubic_to_func(hb_x *, void *, void *, void *);

enum { STRING = 71, NUMBER, ARRAY, DICTIONARY, STYLED, FONT, LINE, RUN, PATH };
typedef struct object {
    int kind, refs;
    long count;
    uint16_t *units;
    int32_t number;
    struct object *a[2];
    hb_x *font;
    double size;
    uint32_t glyph;
    info *infos;
    place *places;
    double start;
    struct object **items;
} object;

const char *kCTFontAttributeName = "font", *kCTWritingDirectionAttributeName = "way";
long kCFTypeArrayCallBacks[5], kCFTypeDictionaryKeyCallBacks[6], kCFTypeDictionaryValueCallBacks[5];
static long alive;

static object *make(int kind) {
    object *o = calloc(1, sizeof *o);
    o->kind = kind;
    o->refs = 1;
    alive++;
    return o;
}
static object *is(object *o, int kind) {
    if (!o || o->kind != kind || o->refs < 1) {
        fprintf(stderr, "fake CoreText: wanted kind %d\n", kind);
        abort();
    }
    return o;
}
static object *keep(object *o) { o->refs++; return o; }
void CFRelease(object *o) {
    if (o->refs < 1 || o->kind < STRING || o->kind > PATH) abort();
    if (--o->refs) return;
    alive--;
    for (int i = 0; i < 2; i++) if (o->a[i]) CFRelease(o->a[i]);
    if (o->items) for (long i = 0; i < o->count; i++) CFRelease(o->items[i]);
    o->kind = 0; /* never given back, so that a later use is noticed */
}
__attribute__((destructor)) static void tell(void) { fprintf(stderr, "alive=%ld\n", alive); }

object *CFStringCreateWithCharacters(void *z, const uint16_t *units, long count) {
    object *o = make(STRING);
    o->units = malloc(2 * count + 2);
    memcpy(o->units, units, 2 * count);
    o->count = count;
    return o;
}
object *CFStringCreateWithCString(void *z, const char *text, uint32_t encoding) {
    if (encoding != 0x08000100) abort();
    object *o = make(STRING);
    o->units = (uint16_t *)strdup(text);
    return o;
}
object *CFNumberCreate(void *z, long kind, const int32_t *from) {
    if (kind != 3) abort();
    object *o = make(NUMBER);
    o->number = *from;
    return o;
}
object *CFArrayCreate(void *z, object **from, long count, void *calls) {
    if (count != 1 || calls != kCFTypeArrayCallBacks) abort();
    object *o = make(ARRAY);
    o->a[0] = keep(is(from[0], NUMBER));
    return o;
}
object *CFDictionaryCreate(void *z, const char **keys, object **values, long count, void *k, void *v) {
    if (count != 2 || k != kCFTypeDictionaryKeyCallBacks || v != kCFTypeDictionaryValueCallBacks) abort();
    if (keys[0] != kCTFontAttributeName || keys[1] != kCTWritingDirectionAttributeName) abort();
    object *o = make(DICTIONARY);
    o->a[0] = keep(is(values[0], FONT));
    o->a[1] = keep(is(values[1], ARRAY));
    return o;
}
object *CFDictionaryGetValue(object *o, const char *key) {
    return key == kCTFontAttributeName ? is(o, DICTIONARY)->a[0] : NULL;
}
object *CFAttributedStringCreate(void *z, object *text, object *looks) {
    object *o = make(STYLED);
    o->a[0] = keep(is(text, STRING));
    o->a[1] = keep(is(looks, DICTIONARY));
    return o;
}
uint8_t CFEqual(object *a, object *b) { return is(a, FONT)->font == is(b, FONT)->font; }
long CFArrayGetCount(object *o) { return is(o, LINE)->count; }
object *CFArrayGetValueAtIndex(object *o, long i) { return is(o, LINE)->items[i]; }

static object *font_of(const char *path, double size) {
    static struct { char *path; hb_x *font; } known[64];
    int i = 0;
    while (known[i].path && strcmp(known[i].path, path)) i++;
    if (!known[i].path) {
        known[i].path = strdup(path);
        known[i].font = hb_font_create(hb_face_create(hb_blob_create_from_file(path), 0));
        hb_font_set_scale(known[i].font, 2048, 2048);
    }
    object *o = make(FONT);
    o->font = known[i].font;
    o->size = size;
    return o;
}
object *CTFontCreateUIFontForLanguage(uint32_t kind, double size, void *language) {
    return kind == 2 ? font_of(getenv("FAKE_FONT"), size) : NULL;
}
object *CTFontCreateWithName(object *name, double size, void *matrix) {
    is(name, STRING);
    return font_of(getenv("FAKE_FONT"), size);
}
static double extent(object *o, int i) {
    int32_t sizes[12] = {0};
    hb_font_get_h_extents(is(o, FONT)->font, sizes);
    return (i == 1 ? -sizes[i] : sizes[i]) * o->size / 2048;
}
double CTFontGetAscent(object *o) { return extent(o, 0); }
double CTFontGetDescent(object *o) { return extent(o, 1); }
double CTFontGetLeading(object *o) { return extent(o, 2); }
uint8_t CTFontGetGlyphsForCharacters(object *o, const uint16_t *units, uint16_t *to, long count) {
    uint32_t point = units[0], glyph = 0;
    if (count == 2) point = 0x10000 + ((units[0] - 0xD800u) << 10) + (units[1] - 0xDC00u);
    hb_font_get_nominal_glyph(is(o, FONT)->font, point, &glyph);
    to[0] = glyph;
    if (count == 2) to[1] = 0;
    return glyph != 0;
}
/* FAKE_FONTS: paths with a colon between them, asked in this order. */
object *CTFontCreateForString(object *o, object *text, long from, long count) {
    is(o, FONT);
    is(text, STRING);
    if (from != 0 || count != text->count) abort();
    char *list = strdup(getenv("FAKE_FONTS") ? getenv("FAKE_FONTS") : ""), *rest = list, *path;
    while ((path = strsep(&rest, ":"))) {
        if (!*path) continue;
        object *f = font_of(path, o->size);
        int fits = 1;
        for (long i = 0; i < count; i++) {
            uint32_t point = text->units[i], glyph;
            if (point >= 0xDC00 && point < 0xE000) continue;
            if (point >= 0xD800 && point < 0xDC00)
                point = 0x10000 + ((point - 0xD800) << 10) + (text->units[i + 1] - 0xDC00u);
            if ((point >= 0x200B && point <= 0x200F) || (point >= 0xFE00 && point <= 0xFE0F)) continue;
            fits &= hb_font_get_nominal_glyph(f->font, point, &glyph) != 0;
        }
        if (fits) { free(list); return f; }
        CFRelease(f);
    }
    free(list);
    return keep(o);
}

enum { COMMON = 0x5A797979, INHERITED = 0x5A696E68 };
static uint32_t script_at(object *text, long i) {
    uint32_t point = text->units[i];
    if (point >= 0xDC00 && point < 0xE000) point = text->units[--i];
    if (point >= 0xD800 && point < 0xDC00)
        point = 0x10000 + ((point - 0xD800) << 10) + (text->units[i + 1] - 0xDC00u);
    return hb_unicode_script(hb_unicode_funcs_get_default(), point);
}
/* Three glyphs a run. */
static void add_runs(object *line, object *looks, hb_x *b, double *pen) {
    unsigned count;
    info *infos = hb_buffer_get_glyph_infos(b, &count);
    place *places = hb_buffer_get_glyph_positions(b, &count);
    for (unsigned i = 0; i < count; i += 3) {
        object *run = make(RUN);
        run->count = count - i < 3 ? count - i : 3;
        run->a[0] = keep(looks);
        run->infos = malloc(3 * sizeof(info));
        run->places = malloc(3 * sizeof(place));
        memcpy(run->infos, infos + i, run->count * sizeof(info));
        memcpy(run->places, places + i, run->count * sizeof(place));
        run->start = *pen;
        for (long k = 0; k < run->count; k++) *pen += run->places[k].ax;
        line->items[line->count++] = run;
    }
}
object *CTLineCreateWithAttributedString(object *styled) {
    object *text = is(styled, STYLED)->a[0], *looks = styled->a[1], *font = looks->a[0];
    int way = looks->a[1]->a[0]->number;
    if (way != 2 && way != 3) abort();
    object *line = make(LINE);
    line->items = calloc(4 * text->count + 1, sizeof(object *));
    /* CoreText cuts at scripts itself. Signs belong to the script before them. */
    uint32_t *scripts = calloc(text->count + 1, 4), script = 0;
    for (long i = 0; i < text->count; i++) {
        uint32_t own = script_at(text, i);
        if (own != COMMON && own != INHERITED) {
            if (!script) for (long k = 0; k < i; k++) scripts[k] = own;
            script = own;
        }
        scripts[i] = script ? script : COMMON;
    }
    double pen = 0;
    long from = way == 3 ? text->count : 0;
    while (way == 3 ? from > 0 : from < text->count) {
        long to = from;
        if (way == 3) while (from > 0 && scripts[from - 1] == scripts[to - 1]) from--;
        else while (to < text->count && scripts[to] == scripts[from]) to++;
        hb_x *b = hb_buffer_create();
        if (!getenv("FAKE_JOINED")) hb_buffer_set_cluster_level(b, 2);
        hb_buffer_add_utf16(b, text->units, text->count, from, to - from);
        hb_buffer_set_direction(b, way == 3 ? 5 : 4);
        hb_buffer_set_script(b, scripts[from]);
        hb_shape(font->font, b, NULL, 0);
        add_runs(line, looks, b, &pen);
        hb_buffer_destroy(b);
        if (way != 3) from = to;
    }
    free(scripts);
    return line;
}
object *CTLineGetGlyphRuns(object *o) { return is(o, LINE); }
long CTRunGetGlyphCount(object *o) { return is(o, RUN)->count; }
object *CTRunGetAttributes(object *o) { return is(o, RUN)->a[0]; }
static void whole(object *o, long from, long count) {
    if (from != 0 || count != is(o, RUN)->count) abort();
}
void CTRunGetGlyphs(object *o, long from, long count, uint16_t *to) {
    whole(o, from, count);
    for (long i = 0; i < count; i++) to[i] = o->infos[i].id;
}
void CTRunGetStringIndices(object *o, long from, long count, long *to) {
    whole(o, from, count);
    for (long i = 0; i < count; i++) to[i] = o->infos[i].cluster;
}
void CTRunGetAdvances(object *o, long from, long count, double *to) {
    whole(o, from, count);
    double unit = o->a[0]->a[0]->size / 2048;
    for (long i = 0; i < count; i++) { to[2 * i] = o->places[i].ax * unit; to[2 * i + 1] = 0; }
}
void CTRunGetPositions(object *o, long from, long count, double *to) {
    whole(o, from, count);
    double unit = o->a[0]->a[0]->size / 2048, pen = o->start;
    for (long i = 0; i < count; i++) {
        to[2 * i] = (pen + o->places[i].x) * unit;
        to[2 * i + 1] = o->places[i].y * unit;
        pen += o->places[i].ax;
    }
}

object *CTFontCreatePathForGlyph(object *o, uint16_t glyph, void *matrix) {
    object *p = make(PATH);
    p->font = is(o, FONT)->font;
    p->size = o->size;
    p->glyph = glyph;
    return p;
}
typedef struct { int32_t kind; double *points; } element;
typedef struct { void *info; void (*call)(void *, const element *); double unit; } walk;
static void tell_step(walk *w, int kind, int count, const float *from) {
    double points[6];
    for (int i = 0; i < 2 * count; i++) points[i] = from[i] * w->unit;
    element e = {kind, points};
    w->call(w->info, &e);
}
static void move(void *d, walk *w, void *s, float x, float y, void *u) { float p[] = {x, y}; tell_step(w, 0, 1, p); }
static void line(void *d, walk *w, void *s, float x, float y, void *u) { float p[] = {x, y}; tell_step(w, 1, 1, p); }
static void quad(void *d, walk *w, void *s, float a, float b, float x, float y, void *u) {
    float p[] = {a, b, x, y};
    tell_step(w, 2, 2, p);
}
static void cubic(void *d, walk *w, void *s, float a, float b, float c, float e, float x, float y, void *u) {
    float p[] = {a, b, c, e, x, y};
    tell_step(w, 3, 3, p);
}
void CGPathApply(object *p, void *info, void (*call)(void *, const element *)) {
    static hb_x *pen;
    if (!pen) {
        pen = hb_draw_funcs_create();
        hb_draw_funcs_set_move_to_func(pen, move, NULL, NULL);
        hb_draw_funcs_set_line_to_func(pen, line, NULL, NULL);
        hb_draw_funcs_set_quadratic_to_func(pen, quad, NULL, NULL);
        hb_draw_funcs_set_cubic_to_func(pen, cubic, NULL, NULL);
    }
    walk w = {info, call, is(p, PATH)->size / 2048};
    hb_font_draw_glyph(p->font, p->glyph, pen, &w);
    element end = {4, NULL};
    call(info, &end);
}
