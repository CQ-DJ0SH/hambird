#include "canvas.h"
#include <string.h>
#include "font5x7.h"

namespace gfx {

void Canvas::clear(Colour c) { memset(buf, c * 0x55, sizeof buf); }

void Canvas::pixel(int x, int y, Colour c) {
  if (x < 0 || y < 0 || x >= WIDTH || y >= HEIGHT) return;
  const size_t i = (size_t)(y * WIDTH + x);
  const unsigned shift = 6 - 2 * (i % 4);           // the leftmost pixel is in the top bits
  buf[i / 4] = (uint8_t)((buf[i / 4] & ~(3u << shift)) | ((unsigned)c << shift));
}

Colour Canvas::at(int x, int y) const {
  const size_t i = (size_t)(y * WIDTH + x);
  return (Colour)((buf[i / 4] >> (6 - 2 * (i % 4))) & 3);
}

void Canvas::rect(int x, int y, int w, int h, Colour c) {
  for (int j = y; j < y + h; j++)
    for (int i = x; i < x + w; i++) pixel(i, j, c);
}

// Decodes one character and returns its index in the font
static unsigned glyph(const char *&s) {
  const uint8_t c = (uint8_t)*s++;
  if (c >= 32 && c <= 126) return c - 32u;
  if (c == 0xC3 && *s) {
    switch ((uint8_t)*s++) {
      case 0xA4: return 95; case 0xB6: return 96; case 0xBC: return 97;
      case 0x84: return 98; case 0x96: return 99; case 0x9C: return 100; case 0x9F: return 101;
    }
    return '?' - 32;
  }
  while (((uint8_t)*s & 0xC0) == 0x80) s++;         // skip the rest of another multi-byte character
  return '?' - 32;
}

int Canvas::text(int x, int y, const char *s, int scale, Colour c) {
  while (*s) {
    const uint8_t *g = FONT_5X7[glyph(s)];
    for (int col = 0; col < 5; col++)
      for (int row = 0; row < 8; row++)
        if (g[col] >> row & 1) rect(x + col * scale, y + row * scale, scale, scale, c);
    x += 6 * scale;
  }
  return x;
}

int Canvas::textWidth(const char *s, int scale) {
  int n = 0;
  while (*s) { glyph(s); n++; }
  return n ? (6 * n - 1) * scale : 0;
}

}
