package com.mystorybook.reader.core

import java.text.Normalizer

/**
 * 말로 들은 글 → 책. 설계: references/voice.md 7절.
 *
 * 표지 글자 맞추기([TitleMatcher])와 따로다. 아이는 한 낱말("콩")로도 부르고, 틀기 전에 되물으므로 여러 권을 줄 수 있다.
 */
object SpokenTitle {
    private const val MAX_BOOKS = 3
    private const val WORD = 0.8           // 낱말 하나를 자모로 견줌: 두 글자 낱말은 한 자모까지. 한 글자 낱말은 똑같아야 함
    private const val WHOLE = 0.85         // 제목을 통째로 말했을 때
    private const val WHOLE_STRICT = 0.9
    private const val COMMON = 3           // 이만큼의 책에 든 낱말 하나만으로는 묻지 않는다(바로 듣기)

    /** 뒤에 붙는 시키는 말. 붙여 쓴 모양으로 둔다("틀어 줘" = "틀어줘"). 제목에 든 말일 수 있어 떼기 전 것도 견준다. */
    private val COMMANDS = setOf(
        "틀어", "틀어줘", "틀어줘요", "틀어주세요", "틀어줄래", "읽어", "읽어줘", "읽어줘요", "읽어주세요", "읽어줄래",
        "보여줘", "보여주세요", "들려줘", "들려주세요", "해줘", "해주세요", "켜줘", "줘", "줘요", "주세요", "줄래",
        "볼래", "볼거야", "볼게", "보자", "읽자", "듣자", "듣고싶어", "보고싶어",
    )
    private val FILLERS = setOf("나", "이거", "그거", "저거", "이번엔", "이번에는", "책", "그림책", "또", "다시", "음", "어", "있잖아")
    private val PARTICLES = listOf("이랑", "에서", "하고", "은", "는", "이", "가", "을", "를", "도", "만", "요", "랑", "에")
    private val YES = setOf("응", "응응", "웅", "네", "네네", "예", "그래", "그래요", "좋아", "좋아요", "맞아", "맞아요")
    private val NO = setOf("아니", "아니야", "아니요", "아니에요", "아냐", "싫어", "싫어요", "안해", "안할래", "안볼래", "안봐", "말고")

    enum class Answer { YES, NO, OTHER }

    /** "응"·"아니". 헷갈리는 대답("으응", "어?")은 [Answer.OTHER] 라 틀지 않는다. */
    fun answer(heard: String): Answer {
        val words = words(heard)
        if (words.isEmpty()) return Answer.OTHER
        if (words.any { it in NO } || words.joinToString("") in NO) return Answer.NO
        // "응", "틀어 줘", "응 읽어 줘" 는 예. 다른 말이 남으면 아니다.
        return if (commandForms(words.dropWhile { it in YES }).last().isEmpty()) Answer.YES else Answer.OTHER
    }

    /** [answer] 가 NO 인 말에서 '아니·말고'를 뺀 나머지. "아니 곰" → "곰". */
    fun afterNo(heard: String): String = words(heard).filter { it !in NO }.joinToString(" ")

    /**
     * 들은 말에 맞는 책 0~3권, 잘 맞는 것부터.
     *
     * [aliases] 는 어른이 정한 말 → 책 key, [learned] 는 두 번 넘게 확인된 말 → 책 key(둘 다 말의 [Titles.key] 로 찾음),
     * [avoid] 는 이 말에는 '아니'가 더 많았던 책 key. [strict] 는 누르지 않고 듣는 중이라
     * 말한 낱말이 모두 그 책 것이고, 흔한 낱말 하나가 아닐 때만 답한다.
     */
    fun find(
        heard: String,
        books: List<Book>,
        aliases: Map<String, String> = emptyMap(),
        learned: Map<String, String> = emptyMap(),
        avoid: Set<String> = emptySet(),
        strict: Boolean = false,
    ): List<Book> {
        val words = words(heard)
        if (words.isEmpty()) return emptyList()
        val forms = commandForms(words)
        val content = forms.last().filter { it !in FILLERS }
        val contents = listOf(content, content.map(::stripParticle)).filter { it.isNotEmpty() }.distinct()
        val keys = (forms + contents).map { it.joinToString("") }.filter { it.isNotEmpty() }.distinct()

        val pieces = books.associateWith(::pieces)
        val holders = HashMap<String, Int>()     // 낱말 → 그 낱말이 제목에 든 책 수
        pieces.values.forEach { set -> set.forEach { holders[it] = (holders[it] ?: 0) + 1 } }

        val scored = books.mapNotNull { book ->
            val score = when {
                keys.any { aliases[it] == book.key } -> 4.0
                keys.any { it == book.key } -> 3.0
                else -> maxOf(
                    if (keys.any { learned[it] == book.key }) 2.5 else 0.0,
                    whole(keys, book.key, strict),
                    contents.filterNot { wrongVolume(it.joinToString(""), book.key) }
                        .maxOfOrNull { partial(it, pieces.getValue(book), holders, strict) } ?: 0.0,
                )
            }
            if (score <= 0.0 || (score < 3.0 && book.key in avoid)) null else book to score
        }
        val top = scored.maxOfOrNull { it.second } ?: return emptyList()
        val margin = if (top >= 3.0) 0.0 else if (top >= 2.0) 0.1 else 0.15
        return scored.filter { it.second >= top - margin }
            .sortedWith(compareByDescending<Pair<Book, Double>> { it.second }.thenBy { it.first.key })
            .take(MAX_BOOKS).map { it.first }
    }

    /** 제목을 통째로 말한 것에 가까우면 2~3, 아니면 0. */
    private fun whole(keys: List<String>, title: String, strict: Boolean): Double {
        val least = if (strict) WHOLE_STRICT else WHOLE
        val best = keys.filter { it.length >= 3 && !wrongVolume(it, title) }.maxOfOrNull { similarity(it, title) } ?: 0.0
        return if (best >= least) 2.0 + best else 0.0
    }

    /** 제목의 낱말 몇 개만 말했을 때 1~2(드문 낱말일수록, 많이 맞을수록 큼), 아니면 0. */
    private fun partial(said: List<String>, title: Set<String>, holders: Map<String, Int>, strict: Boolean): Double {
        val matched = said.mapNotNull { word ->
            title.filter { same(word, it) }.minOfOrNull { holders.getValue(it) }
        }
        if (matched.isEmpty()) return 0.0
        if (strict && matched.size < said.size) return 0.0
        if (matched.size * 2 < said.size) return 0.0
        val rarest = matched.minOf { it }
        if (strict && matched.size == 1 && rarest >= COMMON) return 0.0
        return 1.0 + 0.5 * matched.size / said.size + 0.4 / rarest
    }

    /** 제목에서 아이가 부를 만한 조각: 낱말, 조사를 뗀 낱말, 붙여 부른 2~3낱말. */
    private fun pieces(book: Book): Set<String> {
        val words = words(book.title)
        val joined = (2..3).flatMap { size -> if (words.size < size) emptyList() else words.windowed(size) { it.joinToString("") } }
        return (words + words.map(::stripParticle) + joined).toSet()
    }

    private fun same(said: String, title: String): Boolean = said == title ||
        (said.length >= 2 && title.length >= 2 && !wrongVolume(said, title) && similarity(said, title) >= WORD)

    /** 말한 권 번호와 제목의 번호가 다르면 그 책이 아니다. 번호를 안 말하면 여러 권을 함께 묻는다. */
    private fun wrongVolume(said: String, title: String): Boolean {
        val mine = numbers(said)
        val theirs = numbers(title)
        return mine.isNotEmpty() && theirs.isNotEmpty() && mine != theirs
    }

    private fun numbers(text: String): List<String> = Regex("\\d+").findAll(text).map { it.value }.toList()

    private fun similarity(a: String, b: String): Double {
        val left = Normalizer.normalize(a, Normalizer.Form.NFD)
        val right = Normalizer.normalize(b, Normalizer.Form.NFD)
        return 1.0 - TitleMatcher.distance(left, right).toDouble() / maxOf(left.length, right.length)
    }

    private fun words(text: String): List<String> = Normalizer.normalize(text, Normalizer.Form.NFC)
        .split(Regex("[^\\p{L}\\p{N}]+")).map(Titles::key).filter { it.isNotEmpty() }

    /** 뒤의 시키는 말을 하나씩 떼어 가며 만든 모양들. 첫째는 그대로, 마지막은 다 뗀 것(빌 수 있음). */
    private fun commandForms(words: List<String>): List<List<String>> {
        val forms = mutableListOf(words)
        var now = words
        while (true) {
            val size = (3 downTo 1).firstOrNull { now.size >= it && now.takeLast(it).joinToString("") in COMMANDS } ?: break
            now = now.dropLast(size)
            forms += now
        }
        return forms
    }

    private fun stripParticle(word: String): String {
        val particle = PARTICLES.firstOrNull { word.length > it.length && word.endsWith(it) } ?: return word
        return word.dropLast(particle.length)
    }
}
