/* The first settings without a cable: a unit that has none, or whose set-up button is held while it starts,
 * opens a hotspot of its own and shows one page there (core/setup.c). This file brings the hotspot, hands out
 * addresses to whoever joins (a small DHCP server), says that every name is this unit (a small DNS server), so
 * a phone that looks for the internet lands on the page and opens it by itself, and answers the page's requests.
 * The amplifier stays off. */
#include <stdio.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/cyw43_arch.h"
#include "pico/unique_id.h"
#include "lwip/tcp.h"
#include "lwip/udp.h"
#include "../core/hb.h"
#include "board.h"

static char ap_name[24], ap_password[11];
static volatile bool given;            /* the form was filled in: `kept` is to be saved, outside the network's callbacks */
static hb_setup kept;

const char *setup_name(void) {
    if (!ap_name[0]) {
        pico_unique_board_id_t id;
        pico_get_unique_board_id(&id);
        snprintf(ap_name, sizeof ap_name, "HamBird-Unit-%02X%02X", id.id[PICO_UNIQUE_BOARD_ID_SIZE_BYTES - 2], id.id[PICO_UNIQUE_BOARD_ID_SIZE_BYTES - 1]);
        hb_setup_password(id.id, PICO_UNIQUE_BOARD_ID_SIZE_BYTES, ap_password);
    }
    return ap_name;
}
const char *setup_password(void) { return setup_name(), ap_password; }

/* ---- addresses for those who join: 192.168.4.16 and up, one per device, the oldest given away again */
#define LEASES 8
static uint8_t lease_mac[LEASES][6];
static int lease_next;

static int lease(const uint8_t *mac) {
    for (int i = 0; i < LEASES; i++)
        if (!memcmp(lease_mac[i], mac, 6)) return i;
    int i = lease_next++ % LEASES;
    memcpy(lease_mac[i], mac, 6);
    return i;
}

static void dhcp_request(void *arg, struct udp_pcb *u, struct pbuf *p, const ip_addr_t *from, u16_t port) {
    static uint8_t m[400];
    struct netif *nif = &cyw43_state.netif[CYW43_ITF_AP];
    const uint8_t *me = (const uint8_t *)&netif_ip4_addr(nif)->addr;
    int n = (int)pbuf_copy_partial(p, m, sizeof m, 0), type = 0;
    const uint8_t *asked = NULL;
    (void)arg, (void)from, (void)port;
    pbuf_free(p);
    if (n < 244 || m[0] != 1 || m[2] != 6 || memcmp(m + 236, "\x63\x82\x53\x63", 4)) return;
    for (int i = 240; i + 1 < n && m[i] != 255;) {
        if (!m[i]) {
            i++;
            continue;
        }
        if (i + 2 + m[i + 1] > n) break;
        if (m[i] == 53 && m[i + 1] == 1) type = m[i + 2];
        if (m[i] == 50 && m[i + 1] == 4) asked = m + i + 2;
        i += 2 + m[i + 1];
    }
    if (type != 1 && type != 3) return;                    /* discover, request */
    uint8_t mine[4] = {me[0], me[1], me[2], (uint8_t)(16 + lease(m + 28))};
    bool refuse = type == 3 && ((asked && memcmp(asked, mine, 4)) || (!asked && memcmp(m + 12, "\0\0\0\0", 4) && memcmp(m + 12, mine, 4)));
    uint8_t *o = m + 240;
    m[0] = 2;
    memset(m + 12, 0, 12);                                 /* ciaddr, yiaddr, siaddr */
    if (!refuse) memcpy(m + 16, mine, 4);
    memset(m + 44, 0, 192);                                /* server name, file */
    *o++ = 53, *o++ = 1, *o++ = refuse ? 6 : type == 1 ? 2 : 5;
    *o++ = 54, *o++ = 4, memcpy(o, me, 4), o += 4;
    if (!refuse) {
        *o++ = 51, *o++ = 4, *o++ = 0, *o++ = 0, *o++ = 0x0e, *o++ = 0x10;       /* an hour */
        *o++ = 1, *o++ = 4, *o++ = 255, *o++ = 255, *o++ = 255, *o++ = 0;
        *o++ = 3, *o++ = 4, memcpy(o, me, 4), o += 4;
        *o++ = 6, *o++ = 4, memcpy(o, me, 4), o += 4;
        char url[40];                                      /* where the page is, for phones that ask this way (RFC 8910) */
        int k = snprintf(url, sizeof url, "http://%s/", ip4addr_ntoa(netif_ip4_addr(nif)));
        *o++ = 114, *o++ = (uint8_t)k, memcpy(o, url, (size_t)k), o += k;
    }
    *o++ = 255;
    int len = (int)(o - m) < 300 ? 300 : (int)(o - m);
    memset(o, 0, (size_t)(m + len - o));
    struct pbuf *answer = pbuf_alloc(PBUF_TRANSPORT, (u16_t)len, PBUF_RAM);
    if (!answer) return;
    memcpy(answer->payload, m, (size_t)len);
    udp_sendto_if(u, answer, IP_ADDR_BROADCAST, 68, nif);
    pbuf_free(answer);
}

/* ---- names: whatever is asked for, it is here */
static void dns_request(void *arg, struct udp_pcb *u, struct pbuf *p, const ip_addr_t *from, u16_t port) {
    static uint8_t q[300], a[320];
    struct netif *nif = &cyw43_state.netif[CYW43_ITF_AP];
    int n = (int)pbuf_copy_partial(p, q, sizeof q, 0);
    (void)arg;
    pbuf_free(p);
    int len = hb_setup_dns(q, n, (const uint8_t *)&netif_ip4_addr(nif)->addr, a, sizeof a);
    if (len <= 0) return;
    struct pbuf *answer = pbuf_alloc(PBUF_TRANSPORT, (u16_t)len, PBUF_RAM);
    if (!answer) return;
    memcpy(answer->payload, a, (size_t)len);
    udp_sendto(u, answer, from, port);
    pbuf_free(answer);
}

/* ---- the page: one request per connection, one connection at a time */
static struct tcp_pcb *guest;
static char request[HB_SETUP_REQUEST], response[HB_SETUP_RESPONSE];
static int request_n;

static void guest_gone(void *arg, err_t err) {
    (void)arg, (void)err;
    guest = NULL;
}

static void guest_end(struct tcp_pcb *pcb) {
    tcp_arg(pcb, NULL), tcp_recv(pcb, NULL), tcp_err(pcb, NULL);
    if (tcp_close(pcb) != ERR_OK) tcp_abort(pcb);
    guest = NULL;
}

static err_t guest_data(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t err) {
    (void)arg;
    if (!p || err != ERR_OK) {
        if (p) pbuf_free(p);
        guest_end(pcb);
        return ERR_OK;
    }
    int take = (int)sizeof request - 1 - request_n, len = 0;
    if (take > p->tot_len) take = p->tot_len;
    pbuf_copy_partial(p, request + request_n, (u16_t)take, 0);
    request_n += take;
    tcp_recved(pcb, p->tot_len);
    pbuf_free(p);
    int full = hb_setup_complete(request, request_n);
    if (!full) return ERR_OK;
    if (full > 0) {
        hb_setup got;
        bool key_set = config.key_set || given;
        const char *home = ip4addr_ntoa(netif_ip4_addr(&cyw43_state.netif[CYW43_ITF_AP]));
        if (hb_setup_answer(request, full, setup_name(), home, key_set, &got, response, sizeof response, &len) && !given) {
            kept = got;
            given = true;
        }
        if (len > 0) tcp_write(pcb, response, (u16_t)len, TCP_WRITE_FLAG_COPY), tcp_output(pcb);
    }
    guest_end(pcb);
    return ERR_OK;
}

static err_t guest_in(void *arg, struct tcp_pcb *pcb, err_t err) {
    (void)arg;
    if (err != ERR_OK || !pcb) return ERR_VAL;
    if (guest) {
        tcp_abort(pcb);
        return ERR_ABRT;
    }
    guest = pcb;
    request_n = 0;
    tcp_recv(pcb, guest_data);
    tcp_err(pcb, guest_gone);
    return ERR_OK;
}

bool setup_start(void) {
    if (cyw43_arch_init()) return false;
    cyw43_arch_enable_ap_mode(setup_name(), setup_password(), CYW43_AUTH_WPA2_AES_PSK);
    cyw43_arch_lwip_begin();
    struct udp_pcb *dhcp = udp_new(), *dns = udp_new();
    struct tcp_pcb *web = tcp_new_ip_type(IPADDR_TYPE_ANY);
    bool ok = dhcp && udp_bind(dhcp, IP_ANY_TYPE, 67) == ERR_OK && dns && udp_bind(dns, IP_ANY_TYPE, 53) == ERR_OK && web && tcp_bind(web, IP_ANY_TYPE, 80) == ERR_OK &&
              (web = tcp_listen_with_backlog(web, 2));
    if (ok) {
        ip_set_option(dhcp, SOF_BROADCAST);
        udp_recv(dhcp, dhcp_request, NULL);
        udp_recv(dns, dns_request, NULL);
        tcp_accept(web, guest_in);
    }
    cyw43_arch_lwip_end();
    return ok;
}

/* Called from the main loop: true once the page's settings are in `config`, to be saved. */
bool setup_given(void) {
    if (!given) return false;
    memset(config.ssid, 0, sizeof config.ssid), memset(config.password, 0, sizeof config.password);
    memcpy(config.ssid, kept.ssid, strlen(kept.ssid));
    memcpy(config.password, kept.password, strlen(kept.password));
    if (kept.key[0]) config.key_set = hb_unhex(kept.key, 64, config.key) == 32;
    return true;
}
