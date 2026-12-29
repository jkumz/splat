// libxkbcommon's answers for tests/keymap_test.py.
// cc -shared -fPIC -o keymap_oracle.so keymap_oracle.c -lxkbcommon
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <xkbcommon/xkbcommon.h>

static struct xkb_context *context;
static struct xkb_keymap *map;
static struct xkb_state *state;

static void open_context(void) {
    if (context) return;
    context = xkb_context_new(0);
    xkb_context_set_log_level(context, XKB_LOG_LEVEL_CRITICAL);
}

// Writes the keymap of a layout to a file. Gives 0 if there is one.
int oracle_make(const char *layout, const char *variant, const char *options, const char *path) {
    open_context();
    struct xkb_rule_names names = {"evdev", "pc105", layout, variant, options};
    struct xkb_keymap *made = xkb_keymap_new_from_names(context, &names, 0);
    if (!made) return -1;
    char *text = xkb_keymap_get_as_string(made, XKB_KEYMAP_FORMAT_TEXT_V1);
    FILE *file = fopen(path, "w");
    fputs(text, file);
    fclose(file);
    free(text);
    xkb_keymap_unref(made);
    return 0;
}

// Gives the number of groups, or -1.
int oracle_load(const char *text) {
    open_context();
    if (state) xkb_state_unref(state);
    if (map) xkb_keymap_unref(map);
    state = NULL;
    map = xkb_keymap_new_from_string(context, text, XKB_KEYMAP_FORMAT_TEXT_V1, 0);
    if (!map) return -1;
    state = xkb_state_new(map);
    return xkb_keymap_num_layouts(map);
}

int oracle_repeats(uint32_t key) { return xkb_keymap_key_repeats(map, key); }

// The symbols of a key for 256 modifier states.
void oracle_fill(uint32_t key, uint32_t group, uint32_t *out) {
    for (uint32_t i = 0; i < 256; i++) {
        xkb_state_update_mask(state, i, 0, 0, 0, 0, group);
        out[i] = xkb_state_key_get_one_sym(state, key);
    }
}
