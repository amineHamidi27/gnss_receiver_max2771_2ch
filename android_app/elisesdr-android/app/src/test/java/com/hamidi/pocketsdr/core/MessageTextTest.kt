// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MessageTextTest {

    @Test fun acarsLabels() {
        assertEquals("test de liaison", MessageText.acarsLabel("Q0"))
        assertEquals("mode demande (aucune donnée)", MessageText.acarsLabel("_\u007f"))
        assertEquals("défini par l'utilisateur", MessageText.acarsLabel("1a"))
        assertEquals("défini par l'utilisateur", MessageText.acarsLabel("4n"))
        assertEquals("informations fret", MessageText.acarsLabel("4m"))          // explicit entry wins over the range
        assertEquals("message descendant adressé par l'équipage", MessageText.acarsLabel("85"))
        assertNull(MessageText.acarsLabel("SA"))                                  // not in the reference table
        assertNull(MessageText.acarsLabel("X"))
    }

    @Test fun textOrBinary() {
        assertTrue(MessageText.isText("POS N12 E3\r\n".toByteArray()))
        assertFalse(MessageText.isText(byteArrayOf(0x01, 0x7f, 0x00, 0x12, 0x55, 0x80.toByte())))
        assertTrue(MessageText.isText("OK".toByteArray()))
        assertFalse(MessageText.isText("A".toByteArray()))                       // too short to call it text
        assertTrue(MessageText.isText("Arrivée à l'heure".toByteArray(Charsets.ISO_8859_1)))
    }

    @Test fun emptyPagerText() {
        val p = PagerMessage(0.0, 0L, 123, 1, 5, "\u0002\u0003", true)
        assertTrue(MessageText.pagerContent(p).endsWith("Texte : (vide)"))
    }

    @Test fun cleanKeepsLinesAndMarksControls() {
        assertEquals("ab\ncd·e", MessageText.clean("ab\r\ncd\u0002e\u0003"))
    }

    @Test fun sbdBinaryIsSaidSo() {
        val m = SbdMessage(0.0, 0L, false, "0", ByteArray(0), byteArrayOf(0x01, 0x02, 0x03, 0x04, 0x05))
        assertTrue(MessageText.sbdSummary(m).endsWith("données binaires"))
        assertTrue(MessageText.sbdContent(m, "01 02 03 04 05").contains("pas du texte"))
    }

    @Test fun acarsContentNamesFields() {
        val a = AcarsMessage(0.0, 0L, true, ByteArray(0), "2", "F-ABCD", "NAK", "H1", null, "5", "M01A", "AF1234",
            "HELLO\r\nWORLD", false)
        val c = MessageText.acarsContent(a)
        assertTrue(c.contains("Avion (immatriculation) : F-ABCD"))
        assertTrue(c.contains("Vol : AF1234"))
        assertTrue(c.contains("Accusé de réception : aucun"))
        assertTrue(c.endsWith("Texte :\nHELLO\nWORLD"))
        assertTrue(MessageText.acarsSummary(a).startsWith("ACARS avion -> sol : message vers / depuis"))
    }
}
