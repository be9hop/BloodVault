// Apple's installed English embeddings only. All mutable state, including
// the vocabulary cache, belongs to a single retrieval on the worker thread.
#import <NaturalLanguage/NaturalLanguage.h>
#include <math.h>

@interface BVRecall : NSObject
@property(nonatomic, strong) NLEmbedding *words;
@property(nonatomic, strong) NLEmbedding *sentences;
@property(nonatomic, strong) NSData *query;
@property(nonatomic, strong) NSData *sentence;
@property(nonatomic, strong) NSMutableDictionary<NSString *, NSData *> *vocabulary;
@property(nonatomic, strong) NSSet<NSString *> *stop;
@end
@implementation BVRecall
@end

static NSString *decode(const uint8_t *text, size_t len) {
    return [[NSString alloc] initWithBytes:text length:len encoding:NSUTF8StringEncoding];
}

static NSData *normalize(NSMutableData *data) {
    float *v = data.mutableBytes;
    size_t n = data.length / sizeof(float);
    double norm = 0;
    for (size_t i = 0; i < n; i++) norm += v[i] * v[i];
    if (!(norm > 0)) return nil;
    float scale = 1.0 / sqrt(norm);
    for (size_t i = 0; i < n; i++) v[i] *= scale;
    return data;
}

static NSData *vector(NLEmbedding *model, NSString *text) {
    if (!model || !text.length) return nil;
    NSMutableData *v = [NSMutableData dataWithLength:model.dimension * sizeof(float)];
    return [model getVector:v.mutableBytes forString:text] ? normalize(v) : nil;
}

static NSData *centroid(BVRecall *q, NSString *text) {
    NSUInteger n = q.words.dimension;
    if (!n) return nil;
    NSMutableData *data = [NSMutableData dataWithLength:n * sizeof(float)];
    float *sum = data.mutableBytes;
    NSCharacterSet *separators = NSCharacterSet.letterCharacterSet.invertedSet;
    for (NSString *token in [text.lowercaseString componentsSeparatedByCharactersInSet:separators]) {
        if (token.length < 2 || token.length > 64 || [q.stop containsObject:token]) continue;
        NSData *word = q.vocabulary[token];
        if (!word) {
            word = vector(q.words, token) ?: [NSData data];
            if (q.vocabulary.count < 16384) q.vocabulary[token] = word;
        }
        if (!word.length) continue;
        const float *v = word.bytes;
        for (NSUInteger i = 0; i < n; i++) sum[i] += v[i];
    }
    return normalize(data);
}

uint64_t bv_memory_open(const uint8_t *bytes, size_t count) {
    @autoreleasepool {
        NSString *text = decode(bytes, count);
        BVRecall *q = [BVRecall new];
        q.words = [NLEmbedding wordEmbeddingForLanguage:NLLanguageEnglish];
        q.sentences = [NLEmbedding sentenceEmbeddingForLanguage:NLLanguageEnglish];
        q.stop = [NSSet setWithArray:[@"the and with for have how do an is when it what are of will to my in by which me on from did at our was we like or this that about where why who can should would could does were you your get has had"
            componentsSeparatedByString:@" "]];
        q.vocabulary = [NSMutableDictionary dictionary];
        q.query = centroid(q, text);
        q.sentence = vector(q.sentences, text);
        if (!q.query) return 0;
        return (uint64_t)(uintptr_t)CFBridgingRetain(q);
    }
}

int32_t bv_memory_score(uint64_t handle, const uint8_t *bytes, size_t count, int32_t rerank) {
    @autoreleasepool {
        BVRecall *q = (__bridge BVRecall *)(void *)(uintptr_t)handle;
        if (!q) return 0;
        BOOL sentence = rerank != 0;
        NSData *a = sentence ? q.sentence : q.query;
        if (!a) return 0;
        NSString *text = decode(bytes, count);
        NSData *b = sentence ? vector(q.sentences, text) : centroid(q, text);
        if (!b || a.length != b.length) return 0;
        const float *x = a.bytes, *y = b.bytes;
        double dot = 0;
        for (NSUInteger i = 0; i < a.length / sizeof(float); i++) dot += x[i] * y[i];
        return (int32_t)lround(fmin(1, fmax(0, dot)) * 1000);
    }
}

void bv_memory_close(uint64_t handle) {
    if (handle) CFRelease((CFTypeRef)(uintptr_t)handle);
}
