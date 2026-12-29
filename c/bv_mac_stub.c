// Keep the desktop service linkable on hosts without AppKit.
#include <stdint.h>
#include <stddef.h>
int32_t bv_mac_light(void) { return 0; }
int32_t bv_mac_shortcut(int32_t action) { return 0; }
int32_t bv_mac_requested(void) { return 0; }
uint64_t bv_mac_prompt(const uint8_t *folder, size_t count, const uint8_t *error, size_t length) { return 0; }
uint64_t bv_mac_read(uint8_t *output, size_t cap) { return 0; }
void bv_mac_finish(void) {}

// Other platforms use the portable lexical and link ranker.
uint64_t bv_memory_open(const uint8_t *text, size_t count) { return 0; }
int32_t bv_memory_score(uint64_t handle, const uint8_t *text, size_t count, int32_t rerank) { return 0; }
void bv_memory_close(uint64_t handle) {}
