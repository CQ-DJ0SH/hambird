// Frame buffer for the 1.54" four-colour e-ink panel (200 x 200, two bits per pixel in the format
// of the panel controller) with a scalable 5 x 7 font. Independent of the hardware.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace gfx {

constexpr int WIDTH = 200, HEIGHT = 200;
enum Colour : uint8_t { BLACK = 0, WHITE = 1, YELLOW = 2, RED = 3 };

class Canvas {
 public:
  Canvas() { clear(WHITE); }
  void clear(Colour c);
  void pixel(int x, int y, Colour c);
  Colour at(int x, int y) const;
  void rect(int x, int y, int w, int h, Colour c);
  // Text in UTF-8; characters outside the font are drawn as '?'. Returns the x position behind the text.
  int text(int x, int y, const char *s, int scale, Colour c);
  static int textWidth(const char *s, int scale);
  void textCentred(int y, const char *s, int scale, Colour c) { text((WIDTH - textWidth(s, scale)) / 2, y, s, scale, c); }
  const uint8_t *data() const { return buf; }
  static constexpr size_t SIZE = WIDTH * HEIGHT / 4;

 private:
  uint8_t buf[SIZE];
};

}
