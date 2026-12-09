/*
 * Encoder for avbtool's raw-image FEC calls. Format references:
 * AOSP system/extras libfec/include/fec/ecc.h and verity/fec/image.cpp.
 */
#define _FILE_OFFSET_BITS 64
#include <fec.h>
#include <openssl/sha.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

enum { BLOCK_SIZE = 4096, SYMBOLS = 255, FOOTER_SIZE = 60 };

static void store_le(unsigned char *out, uint64_t value, size_t bytes)
{
    for (size_t i = 0; i < bytes; ++i) {
        out[i] = value & 255;
        value >>= 8;
    }
}

static size_t rounds(uint64_t size, unsigned int roots)
{
    size_t group = (SYMBOLS - roots) * BLOCK_SIZE;
    return size / group + (size % group != 0);
}

static int encode(const char *source, const char *target, unsigned int roots)
{
    int result = 1;
    int fd = open(source, O_RDONLY);
    FILE *destination = NULL;
    unsigned char *parity = NULL;
    const unsigned char *input = MAP_FAILED;
    void *rs = NULL;
    struct stat st;
    size_t length = 0;

    if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode) ||
        st.st_size <= 0 || st.st_size % BLOCK_SIZE != 0 ||
        (uint64_t)st.st_size > SIZE_MAX)
        goto cleanup;

    length = (size_t)st.st_size;
    size_t stride = rounds(length, roots) * BLOCK_SIZE;
    if (stride > UINT32_MAX / roots)
        goto cleanup;
    size_t parity_size = stride * roots;
    input = mmap(NULL, length, PROT_READ, MAP_PRIVATE, fd, 0);
    parity = malloc(parity_size);
    rs = init_rs_char(8, 0x11d, 0, 1, roots, 0);
    if (input == MAP_FAILED || !parity || !rs)
        goto cleanup;

    for (size_t i = 0; i < stride; ++i) {
        unsigned char symbols[SYMBOLS];
        for (unsigned int j = 0; j < SYMBOLS - roots; ++j) {
            size_t offset = i + j * stride;
            symbols[j] = offset < length ? input[offset] : 0;
        }
        encode_rs_char(rs, symbols, parity + i * roots);
    }

    unsigned char footer[BLOCK_SIZE] = {0};
    store_le(footer, 0xfecfecfe, 4);
    store_le(footer + 4, 0, 4);
    store_le(footer + 8, FOOTER_SIZE, 4);
    store_le(footer + 12, roots, 4);
    store_le(footer + 16, parity_size, 4);
    store_le(footer + 20, length, 8);
    SHA256(parity, parity_size, footer + 28);
    memcpy(footer + BLOCK_SIZE - FOOTER_SIZE, footer, FOOTER_SIZE);
    destination = fopen(target, "wb");
    if (!destination || fwrite(parity, 1, parity_size, destination) != parity_size ||
        fwrite(footer, 1, sizeof(footer), destination) != sizeof(footer))
        goto cleanup;

    result = 0;
cleanup:
    if (destination && fclose(destination))
        result = 1;
    if (rs)
        free_rs_char(rs);
    free(parity);
    if (input != MAP_FAILED)
        munmap((void *)input, length);
    if (fd >= 0)
        close(fd);
    return result;
}

int main(int argc, char **argv)
{
    int size_only = argc == 5 && !strcmp(argv[1], "--print-fec-size") &&
                    !strcmp(argv[3], "--roots");
    int encode_image = argc == 6 && !strcmp(argv[1], "--encode") &&
                       !strcmp(argv[2], "--roots");
    if (size_only || encode_image) {
        char *end;
        const char *argument = argv[size_only ? 4 : 3];
        unsigned long roots = strtoul(argument, &end, 10);
        if (end != argument && !*end && roots > 0 && roots < SYMBOLS) {
            if (encode_image && encode(argv[4], argv[5], roots) == 0)
                return 0;
            if (size_only) {
                unsigned long long size = strtoull(argv[2], &end, 10);
                if (end != argv[2] && !*end && size <= UINT32_MAX) {
                    printf("%zu\n", (rounds(size, roots) * roots + 1) * BLOCK_SIZE);
                    return 0;
                }
            }
        }
    }
    fputs("fec: invalid arguments or unable to encode raw image\n", stderr);
    return 1;
}
