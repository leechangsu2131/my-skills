package com.mystorybook.reader.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class ReadingPlacesTest {
    private val day = 24L * 60 * 60 * 1000
    private val places = ReadingPlaces()

    @Test fun `하루 안에 돌아오면 3초 앞부터`() {
        places.remember("가", 40_000, 100_000, 1_000)
        places.remember("나", 10_000, 50_000, 2_000)
        assertEquals(37_000, places.startAt("가", 100_000, 60_000))
        assertEquals(7_000, places.startAt("나", 50_000, 60_000))
    }

    @Test fun `3초도 안 읽었으면 0부터`() {
        places.remember("가", 2_000, 100_000, 0)
        assertEquals(0, places.startAt("가", 100_000, 1_000))
    }

    @Test fun `처음 보는 책은 처음부터`() {
        assertEquals(0, places.startAt("가", 100_000, 0))
    }

    @Test fun `다 읽은 책은 처음부터`() {
        places.remember("가", 40_000, 100_000, 0)
        places.finished("가")
        assertEquals(0, places.startAt("가", 100_000, 1_000))
    }

    @Test fun `끝에 닿은 채 떠나도 처음부터`() {
        places.remember("가", 40_000, 100_000, 0)
        places.remember("가", 100_000, 100_000, 1_000)
        assertEquals(0, places.startAt("가", 100_000, 2_000))
        assertTrue(places.places.isEmpty())
    }

    @Test fun `딱 하루까지는 이어 읽고 지나면 처음부터`() {
        places.remember("가", 40_000, 100_000, 5_000)
        assertEquals(37_000, places.startAt("가", 100_000, 5_000 + day))
        assertEquals(0, places.startAt("가", 100_000, 5_000 + day + 1))
    }

    @Test fun `폰 시계가 뒤로 가면 처음부터`() {
        places.remember("가", 40_000, 100_000, 5_000)
        assertEquals(0, places.startAt("가", 100_000, 4_999))
    }

    @Test fun `녹음을 새로 바꿔 길이가 달라지면 처음부터`() {
        places.remember("가", 40_000, 100_000, 0)
        assertEquals(0, places.startAt("가", 120_000, 1_000))
        assertEquals(0, places.startAt("가", 99_999, 1_000))
    }

    @Test fun `길이를 모르면 기억하지 않는다`() {
        places.remember("가", 40_000, -1, 0)
        assertTrue(places.places.isEmpty())
        assertEquals(0, places.startAt("가", -1, 1_000))
    }

    @Test fun `저장했다가 다시 넣으면 이어 읽는다`() {
        places.remember("그림책 달님 안녕", 40_000, 100_000, 0)
        val again = ReadingPlaces(places.places)
        assertEquals(37_000, again.startAt("달님안녕", 100_000, 1_000))
    }
}
