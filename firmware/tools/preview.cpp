// Draws the screens of the receiver on the computer:
//   c++ -std=c++17 -Ilib/gfx tools/preview.cpp lib/gfx/canvas.cpp lib/gfx/screens.cpp -o /tmp/preview && /tmp/preview out
// writes out-call.ppm, out-contact.ppm and out-start.ppm.
#include <stdio.h>
#include <string>
#include "screens.h"

static void save(const gfx::Canvas &c, const std::string &name) {
  static const unsigned char rgb[4][3] = {{0, 0, 0}, {255, 255, 255}, {245, 200, 0}, {200, 0, 0}};
  FILE *f = fopen(name.c_str(), "wb");
  if (!f) return;
  fprintf(f, "P6\n%d %d\n255\n", gfx::WIDTH, gfx::HEIGHT);
  for (int y = 0; y < gfx::HEIGHT; y++)
    for (int x = 0; x < gfx::WIDTH; x++) fwrite(rgb[c.at(x, y)], 1, 3, f);
  fclose(f);
}

int main(int argc, char **argv) {
  const std::string base = argc > 1 ? argv[1] : "screen";
  gfx::Canvas c;
  const char *heard[] = {"DM2ABC", "DO5QRZ", "DL7TT", "DB2XA/P", "DK9LM", "DC4UW", "DG1BER", "DF6PS"};
  screens::call(c, {"DB0SP", 14 * 60 + 32, "DL1XYZ", heard, 8});
  save(c, base + "-call.ppm");
  const char *lines[screens::CONTACT_LINES] = {"Max Mustermann", "Tel. 030 1234567", "max@example.org", "Finderlohn!", ""};
  screens::contact(c, "DL1XYZ", lines);
  save(c, base + "-contact.ppm");
  screens::start(c, "DL1XYZ", 1, "suche Beacon");
  save(c, base + "-start.ppm");
}
