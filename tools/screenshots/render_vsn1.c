// SPDX-License-Identifier: GPL-3.0-or-later
//
// Renders VSN1 screen draw calls with the Grid firmware's own drawing code (grid_gui.c,
// grid_font.c, stb_truetype and the Space Mono font it embeds), so screenshots match the
// hardware pixel for pixel. Built by make_screenshots.py against a pinned grid-fw checkout.
//
// Input (stdin), one call per line, numbers as Lua printed them:
//   af  x1 y1 x2 y2 r g b          draw_area_filled
//   rf  x1 y1 x2 y2 r g b          draw_rectangle_filled
//   r   x1 y1 x2 y2 r g b          draw_rectangle
//   rrf x1 y1 x2 y2 radius r g b   draw_rectangle_rounded_filled
//   rr  x1 y1 x2 y2 radius r g b   draw_rectangle_rounded
//   pof n x1..xn y1..yn r g b      draw_polygon_filled
//   l   x1 y1 x2 y2 r g b          draw_line
//   px  x y r g b                  draw_pixel
//   t   x y size r g b HEXTEXT     draw_text
// Output (stdout): a binary PPM of the 320x240 frame as the panel shows it (18 bits per pixel:
// the low 2 bits of each channel are dropped and re-expanded).

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "grid_font.h"
#include "grid_gui.h"

#define WIDTH 320
#define HEIGHT 240

void grid_platform_printf(char const* fmt, ...) {}

uint32_t clampu32(uint32_t x, uint32_t a, uint32_t b) {
  const uint32_t t = x < a ? a : x;
  return t > b ? b : t;
}

// The firmware's Lua bindings convert every argument with a plain C cast from lua_Number.
static uint16_t u16(double v) { return (uint16_t)v; }
static uint8_t u8(double v) { return (uint8_t)v; }

static int hexval(char c) { return c <= '9' ? c - '0' : (c | 0x20) - 'a' + 10; }

int main(void) {

  static uint8_t buffer[WIDTH * HEIGHT * GRID_GUI_BYTES_PPX];
  struct grid_gui_model gui = {0};
  gui.buffer = buffer;
  gui.size = sizeof(buffer);
  gui.width = WIDTH;
  gui.height = HEIGHT;

  grid_font_init(&grid_font_state);

  char op[8];
  while (scanf("%7s", op) == 1) {
    double a[8];
    if (!strcmp(op, "af") || !strcmp(op, "rf") || !strcmp(op, "r") || !strcmp(op, "l")) {
      scanf("%lf %lf %lf %lf %lf %lf %lf", &a[0], &a[1], &a[2], &a[3], &a[4], &a[5], &a[6]);
      grid_color_t c = grid_gui_color_from_rgb(u8(a[4]), u8(a[5]), u8(a[6]));
      if (!strcmp(op, "af"))
        grid_gui_draw_area_filled(&gui, u16(a[0]), u16(a[1]), u16(a[2]), u16(a[3]), c);
      else if (!strcmp(op, "rf"))
        grid_gui_draw_rectangle_filled(&gui, u16(a[0]), u16(a[1]), u16(a[2]), u16(a[3]), c);
      else if (!strcmp(op, "r"))
        grid_gui_draw_rectangle(&gui, u16(a[0]), u16(a[1]), u16(a[2]), u16(a[3]), c);
      else
        grid_gui_draw_line(&gui, u16(a[0]), u16(a[1]), u16(a[2]), u16(a[3]), c);
    } else if (!strcmp(op, "rrf") || !strcmp(op, "rr")) {
      scanf("%lf %lf %lf %lf %lf %lf %lf %lf", &a[0], &a[1], &a[2], &a[3], &a[4], &a[5], &a[6], &a[7]);
      grid_color_t c = grid_gui_color_from_rgb(u8(a[5]), u8(a[6]), u8(a[7]));
      if (!strcmp(op, "rrf"))
        grid_gui_draw_rectangle_rounded_filled(&gui, u16(a[0]), u16(a[1]), u16(a[2]), u16(a[3]), u16(a[4]), c);
      else
        grid_gui_draw_rectangle_rounded(&gui, u16(a[0]), u16(a[1]), u16(a[2]), u16(a[3]), u16(a[4]), c);
    } else if (!strcmp(op, "pof")) {
      int n = 0;
      scanf("%d", &n);
      uint16_t xs[64], ys[64];
      for (int i = 0; i < n && i < 64; i++) {
        scanf("%lf", &a[0]);
        xs[i] = u16(a[0]);
      }
      for (int i = 0; i < n && i < 64; i++) {
        scanf("%lf", &a[0]);
        ys[i] = u16(a[0]);
      }
      scanf("%lf %lf %lf", &a[0], &a[1], &a[2]);
      grid_gui_draw_polygon_filled(&gui, xs, ys, n, grid_gui_color_from_rgb(u8(a[0]), u8(a[1]), u8(a[2])));
    } else if (!strcmp(op, "px")) {
      scanf("%lf %lf %lf %lf %lf", &a[0], &a[1], &a[2], &a[3], &a[4]);
      grid_gui_draw_pixel(&gui, u16(a[0]), u16(a[1]), grid_gui_color_from_rgb(u8(a[2]), u8(a[3]), u8(a[4])));
    } else if (!strcmp(op, "t")) {
      char hex[1024];
      scanf("%lf %lf %lf %lf %lf %lf %1023s", &a[0], &a[1], &a[2], &a[3], &a[4], &a[5], hex);
      char text[512];
      size_t len = strlen(hex) / 2;
      for (size_t i = 0; i < len; i++) {
        text[i] = (char)(hexval(hex[2 * i]) * 16 + hexval(hex[2 * i + 1]));
      }
      text[len] = 0;
      if (!strcmp(hex, "-")) {
        text[0] = 0; // empty string
      }
      int cursor = 0;
      grid_font_draw_string(&grid_font_state, &gui, u16(a[0]), u16(a[1]), u16(a[2]), text, &cursor,
                            grid_gui_color_from_rgb(u8(a[3]), u8(a[4]), u8(a[5])));
    } else {
      fprintf(stderr, "unknown draw call: %s\n", op);
      return 1;
    }
  }

  // The frame buffer is column major (x * height + y); the panel takes 6 bits per channel.
  printf("P6\n%d %d\n255\n", WIDTH, HEIGHT);
  for (int y = 0; y < HEIGHT; y++) {
    for (int x = 0; x < WIDTH; x++) {
      uint8_t* p = &buffer[(HEIGHT * x + y) * GRID_GUI_BYTES_PPX];
      for (int c = 0; c < 3; c++) {
        uint8_t v = p[c] & 0xFC;
        putchar(v | (v >> 6));
      }
    }
  }
  return 0;
}
