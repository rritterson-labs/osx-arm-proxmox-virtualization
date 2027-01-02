objects := adler32.o crc32.o deflate.o infback.o inffast.o inflate.o inftrees.o trees.o zutil.o compress.o uncompr.o gzclose.o gzlib.o gzread.o gzwrite.o
CFLAGS := -I. -O2 -DZ_HAVE_UNISTD_H
all: example minigzip
libz.a: $(objects)
	ar rcs $@ $^
example: test/example.o libz.a
	$(CC) $(LDFLAGS) -o $@ $^
minigzip: test/minigzip.o libz.a
	$(CC) $(LDFLAGS) -o $@ $^
