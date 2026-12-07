/* Bounded extractor for the Qualcomm v7 ELF layout observed on OPD2415.
 * Extraction and embedded signatures do not establish hardware boot acceptance. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

static unsigned char image[1048577];
static void require(int condition, const char *reason) {
    if (!condition) { fprintf(stderr, "ABL: %s\n", reason); exit(1); }
}
static uint32_t u32(size_t p) {
    return (uint32_t)image[p] | (uint32_t)image[p+1]<<8 |
           (uint32_t)image[p+2]<<16 | (uint32_t)image[p+3]<<24;
}
static size_t der_size(size_t start, size_t end) {
    require(start + 4 <= end && image[start] == 0x30, "invalid DER sequence");
    size_t length = image[start+1], header = 2;
    if (length & 128) {
        size_t count = length & 127;
        require(count >= 1 && count <= 2 && start + 2 + count <= end, "invalid DER length");
        length = 0;
        for (size_t i=0; i<count; i++) length = length*256 + image[start+2+i];
        require(length >= 128, "noncanonical DER length");
        header += count;
    }
    require(header + length <= end - start, "truncated DER");
    return header + length;
}
static void write_data(const char *dir, const char *name, const void *data, size_t length) {
    char path[4096];
    require(snprintf(path, sizeof(path), "%s/%s", dir, name) < (int)sizeof(path), "path too long");
    FILE *out = fopen(path, "wbx");
    require(out != NULL, "cannot create extraction file");
    require(fwrite(data, 1, length, out) == length && fclose(out) == 0, "extraction write failed");
}
static void save(const char *dir, const char *name, size_t start, size_t length) {
    write_data(dir, name, image+start, length);
}
static void authentication(const char *dir, size_t hash, size_t table_length, size_t end, uint32_t software_id) {
    size_t signature=hash+288+table_length, certs=signature+104;
    require(certs+3360 <= end, "bad authentication extent");
    save(dir, "metadata.bin", hash+48, 240);
    save(dir, "signed.bin", hash, 288+table_length);
    unsigned char identity[240];
    memcpy(identity, image+hash+48, sizeof(identity));
    char version[16] = "";
    /* OEM 3.0 layout cross-checked against official Sectools; unknown is not zero. */
    if (u32(hash+48) == software_id && u32(hash+52) == 0 && u32(hash+56) == 3 &&
        u32(hash+60) == 0 && u32(hash+64) == 3 && u32(hash+68) == 0) {
        snprintf(version, sizeof(version), "%u", u32(hash+72));
        memset(identity+24, 0, 4); /* Exclude only the decoded ARV from identity comparison. */
    }
    write_data(dir, "version.txt", version, strlen(version));
    write_data(dir, "metadata-identity.bin", identity, sizeof(identity));
    size_t siglen=der_size(signature, certs);
    for (size_t i=signature+siglen; i<certs; i++) require(image[i] == 0, "signature padding is nonzero");
    save(dir, "signature.der", signature, siglen);
    const char *names[] = {"leaf.der", "intermediate.der", "root.der"};
    size_t at=certs;
    for (int i=0; i<3; i++) { size_t size=der_size(at, certs+3360); save(dir, names[i], at, size); at+=size; }
    for (size_t i=at; i<end; i++) require(image[i] == 255, "unsupported certificate padding");
}
static uint64_t u64(size_t p) { return u32(p) | (uint64_t)u32(p+4)<<32; }
static void xbl_config(const char *dir, size_t n) {
    require(!memcmp(image, "\177ELF\2\1\1\0", 8) && image[16] == 2 && image[17] == 0 &&
            u32(20) == 1 && u64(32) == 64 && image[52] == 64 && image[53] == 0 &&
            image[54] == 56 && image[55] == 0 && image[57] == 0,
            "unsupported XBL configuration ELF header");
    size_t count=image[56], hash=0, hash_length=0, hash_index=0;
    require(count >= 2 && count <= 32 && 64+count*56 <= n, "invalid XBL configuration program headers");
    for (size_t i=0; i<count; i++) {
        size_t p=64+i*56;
        uint64_t offset=u64(p+8), length=u64(p+32);
        require(offset <= n && length <= n-offset, "invalid XBL configuration segment extent");
        if ((u32(p+4) & 0x07000000) == 0x02000000) {
            require(hash == 0 && offset >= 4096, "invalid XBL configuration hash segment");
            hash=(size_t)offset; hash_length=(size_t)length; hash_index=i;
        }
    }
    size_t table_length=count*48;
    require(hash != 0 && hash_length >= 288+table_length+104+3360, "missing XBL configuration authentication");
    const uint32_t header[] = {0,7,24,0,224,0,0,0,104,3360,0,0};
    for (size_t i=0; i<12; i++) require(u32(hash+4*i) == (i == 5 ? table_length : header[i]), "unsupported XBL configuration MBN header");
    authentication(dir, hash, table_length, hash+hash_length, 37);
    /* Verify every program segment through the caller's existing OpenSSL runtime. */
    for (size_t i=0; i<count; i++) {
        size_t p=64+i*56, offset=(size_t)u64(p+8), length=(size_t)u64(p+32);
        if (i == hash_index || length == 0) {
            for (size_t j=0; j<48; j++) require(image[hash+288+i*48+j] == 0, "nonzero empty-segment hash");
        } else {
            char name[32];
            snprintf(name, sizeof(name), "segment-%zu.bin", i); save(dir, name, offset, length);
            snprintf(name, sizeof(name), "segment-%zu.sha384", i); save(dir, name, hash+288+i*48, 48);
        }
    }
}
int main(int argc, char **argv) {
    require(argc == 3 || (argc == 4 && !strcmp(argv[3], "xbl-config")), "usage: abl-inspect IMAGE EMPTY_PRIVATE_DIRECTORY [xbl-config]");
    FILE *in = fopen(argv[1], "rb");
    require(in != NULL, "cannot read image");
    size_t n = fread(image, 1, sizeof(image), in);
    require(!ferror(in) && feof(in) && fclose(in) == 0 && n >= 4096 && n <= 1048576, "image size must be 4KiB..1MiB");
    if (argc == 4) { xbl_config(argv[2], n); return 0; }
    require(!memcmp(image, "\177ELF\1\1\1\0", 8) && image[16] == 2 && image[17] == 0 &&
            image[18] == 40 && image[19] == 0 && u32(20) == 1 && u32(28) == 52 &&
            image[40] == 52 && image[41] == 0 && image[42] == 32 && image[43] == 0 &&
            image[44] == 3 && image[45] == 0, "unsupported ELF header");
    size_t load = u32(88), length = u32(100), hash = u32(120), hashlen = u32(132);
    require(u32(52) == 0 && u32(56) == 0 && u32(68) == 148 &&
            u32(84) == 1 && load == 4096 && length >= 4096 && length <= 1000000 &&
            u32(116) == 0 && hash == load + length && hashlen == 3896 && hash <= n && hashlen <= n-hash,
            "unsupported ELF segment layout");
    for (size_t i=148; i<load; i++) require(image[i] == 0, "unsupported ELF header padding");
    require(!memcmp(image+load+40, "_FVH", 4), "missing UEFI firmware volume");
    /* Only this reviewed MBN v7 shape is understood; no heuristic field decoding. */
    const uint32_t header[] = {0,7,24,0,224,144,0,0,104,3360,0,0};
    for (size_t i=0; i<12; i++) require(u32(hash+4*i) == header[i], "unsupported Qualcomm v7 header");
    size_t table=hash+288, signature=table+144, certs=signature+104;
    require(certs+3360 == hash+hashlen, "bad authentication extent");
    save(argv[2], "elf.bin", 0, 148);
    save(argv[2], "payload.bin", load, length);
    authentication(argv[2], hash, 144, hash+hashlen, 28);
    save(argv[2], "elf.sha384", table, 48);
    save(argv[2], "payload.sha384", table+48, 48);
    size_t at=hash+hashlen;
    for (size_t i=at; i<n; i++) require(image[i] == 0, "unsupported image padding");
    /* A canonical image retains all authenticated bytes and drops zero padding. */
    save(argv[2], "canonical.img", 0, at);
    char path[4096];
    require(snprintf(path, sizeof(path), "%s/layout.json", argv[2]) < (int)sizeof(path), "path too long");
    FILE *layout = fopen(path, "wbx");
    require(layout != NULL, "cannot create layout details");
    require(fprintf(layout, "{\"format\":\"Qualcomm MBN v7 / ELF32 ARM\","
                    "\"image_bytes\":\"%zu\",\"declared_bytes\":\"%zu\","
                    "\"payload_bytes\":\"%zu\",\"load_address\":\"0x%08x\","
                    "\"entry_address\":\"0x%08x\"}", n, at, length, u32(96), u32(24)) > 0
            && fclose(layout) == 0, "cannot write layout details");
    printf("Qualcomm v7 ELF; load=%zu bytes; declared extent=%zu bytes\n", length, at);
    return 0;
}
