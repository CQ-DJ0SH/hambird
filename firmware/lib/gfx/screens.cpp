#include "screens.h"
#include <stdio.h>
#include <string.h>

using namespace gfx;

// Texts on the display: German by default, English with -DHB_LANG_EN
#ifdef HB_LANG_EN
static const char *const T_CALL = "CALL", *const T_HEARD = "last heard";
#else
static const char *const T_CALL = "RUF", *const T_HEARD = "zuletzt geh\xC3\xB6rt";
#endif

namespace screens {

// Largest scale at which the text fits into the width
static int fit(const char *s, int width, int maxScale) {
  int scale = maxScale;
  while (scale > 1 && Canvas::textWidth(s, scale) > width) scale--;
  return scale;
}

void call(Canvas &c, const Call &d) {
  c.clear(WHITE);
  // Head: relay and UTC time, red alarm banner
  c.text(4, 6, d.source, 2, BLACK);
  if (d.minute) {
    char t[8];
    snprintf(t, sizeof t, "%02u:%02uz", (unsigned)(d.minute / 60 % 24), (unsigned)(d.minute % 60));
    c.text(4, 26, t, 2, BLACK);
  }
  c.rect(140, 2, 58, 42, RED);
  const int bs = fit(T_CALL, 54, 3);
  c.text(140 + (58 - Canvas::textWidth(T_CALL, bs)) / 2, 23 - 4 * bs, T_CALL, bs, WHITE);
  c.rect(0, 48, WIDTH, 2, BLACK);

  const int scale = fit(d.target, WIDTH - 8, 5);
  c.textCentred(54 + (48 - 7 * scale) / 2, d.target, scale, BLACK);
  c.rect(0, 106, WIDTH, 2, BLACK);

  c.rect(0, 108, WIDTH, 14, YELLOW);
  c.text(4, 111, T_HEARD, 1, BLACK);
  // Two columns of four lines; a nine-character call sign only fits at scale 1
  for (int i = 0; i < d.heardCount && i < 8; i++) {
    const int scale = fit(d.heard[i], 92, 2);
    c.text(4 + (i % 2) * 100, 126 + (i / 2) * 18 + (scale == 1 ? 4 : 0), d.heard[i], scale, BLACK);
  }
}

void contact(Canvas &c, const char *callsign, const char *const lines[CONTACT_LINES]) {
  c.clear(WHITE);
  c.rect(0, 0, WIDTH, 30, RED);
  c.textCentred(8, "Contact", 2, WHITE);
  c.textCentred(40, callsign, fit(callsign, WIDTH - 8, 4), BLACK);
  c.rect(0, 76, WIDTH, 2, BLACK);
  for (int i = 0; i < CONTACT_LINES; i++)
    if (lines[i] && lines[i][0]) c.text(4, 88 + i * 22, lines[i], fit(lines[i], WIDTH - 8, 2), BLACK);
}

void start(Canvas &c, const char *callsign, unsigned version, const char *status) {
  c.clear(WHITE);
  c.rect(0, 0, WIDTH, 44, YELLOW);
  c.textCentred(10, "HamBird", 3, BLACK);
  c.textCentred(70, callsign, fit(callsign, WIDTH - 8, 4), BLACK);
  char v[24];
  snprintf(v, sizeof v, "Firmware %u", version);
  c.textCentred(130, v, 2, BLACK);
  c.textCentred(160, status, fit(status, WIDTH - 8, 2), RED);
}

}
