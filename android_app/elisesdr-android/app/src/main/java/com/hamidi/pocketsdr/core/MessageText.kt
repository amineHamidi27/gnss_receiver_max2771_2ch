// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
package com.hamidi.pocketsdr.core

/**
 * Human-readable (French) text of the reassembled Iridium messages (SBD, ACARS, pager).
 *
 * Nothing is decoded beyond what the reassembler already gives: SBD payloads are machine-to-machine data
 * in proprietary formats, so they are only classified as text or binary; ACARS gets its label explained
 * and its fields named. ACARS label meanings: http://www.hoka.it/oldweb/tech_info/systems/acarslabel.htm
 * (the reference of iridium-toolkit sbd.py), translated; a label missing there is shown as "label inconnu".
 */
object MessageText {

    private val ACARS_LABELS = mapOf(
        "_\u007f" to "mode demande (aucune donnée)", "_j" to "rien à transmettre",
        "00" to "rapport de situation d'urgence",
        "2s" to "demande météo", "2u" to "météo", "4m" to "informations fret", "4u" to "météo",
        "51" to "demande / envoi de l'heure GMT sol", "52" to "demande de l'heure UTC sol", "53" to "réservé",
        "54" to "adresse sol / feu vert phonie",
        "57" to "compte rendu de position (équipage, alternatif)", "5D" to "demande ATIS",
        "5P" to "suspension temporaire", "5R" to "compte rendu de position (équipage)", "5U" to "demande météo",
        "5Y" to "révision de l'heure d'arrivée ou déroutement (équipage)",
        "5Z" to "message descendant défini par la compagnie",
        "7A" to "données moteur / poussée au décollage (équipage)", "7B" to "message divers (équipage)",
        "80" to "message descendant adressé par l'équipage", "81" to "message descendant équipage (OFF)",
        "A0" to "notification des services ATIS", "A1" to "clairance océanique", "A2" to "non attribué",
        "A3" to "clairance de départ", "A4" to "accusé de clairance de départ",
        "A5" to "demande de compte rendu de position", "A6" to "demande de rapport ADS",
        "A7" to "texte libre vers l'avion", "A8" to "créneau de départ", "A9" to "informations ATIS",
        "B0" to "notification des services ATIS", "B1" to "demande de clairance océanique",
        "B2" to "relecture de clairance océanique", "B3" to "demande de clairance de départ",
        "B4" to "accusé de clairance de départ", "B5" to "compte rendu de position", "B6" to "rapport ADS",
        "B7" to "texte libre vers le contrôle aérien", "B8" to "demande de créneau de départ",
        "B9" to "demande d'informations ATIS",
        "C0" to "vers toutes les imprimantes du cockpit", "C1" to "vers l'imprimante cockpit n° 1",
        "C2" to "vers l'imprimante cockpit n° 2", "C3" to "vers l'imprimante cockpit n° 3",
        "CA" to "imprimante : erreur", "CB" to "imprimante : occupée", "CC" to "imprimante : mode test",
        "CD" to "imprimante : plus de papier", "CE" to "imprimante : dépassement de tampon",
        "CF" to "imprimante : réservé",
        "F3" to "avis émetteur-récepteur de données dédié",
        "H1" to "message vers / depuis un terminal de bord (FMS, imprimante…)",
        "HX" to "message montant non remis",
        "M1" to "message IATA de départ", "M2" to "message IATA d'arrivée", "M3" to "message IATA de retour au parking",
        "M4" to "message IATA de retour après décollage",
        "Q0" to "test de liaison", "Q1" to "comptes rendus départ / arrivée", "Q2" to "heure d'arrivée prévue",
        "Q3" to "mise à l'heure GMT", "Q4" to "circuit phonie occupé", "Q5" to "messages montants non remis",
        "Q6" to "passage phonie -> ACARS", "Q7" to "message de retard",
        "QA" to "sortie du parking / carburant", "QB" to "décollage", "QC" to "atterrissage",
        "QD" to "arrivée au parking / carburant", "QE" to "sortie / carburant / destination",
        "QF" to "arrivée / carburant / destination", "QG" to "sortie / retour au parking", "QH" to "sortie du parking",
        "QK" to "atterrissage", "QL" to "arrivée", "QM" to "informations d'arrivée", "QN" to "déroutement",
        "QX" to "interception : impossible de rendre compte",
        "RA" to "ordre à l'avion d'envoyer un diagnostic", "RB" to "réponse à un ordre",
        ":;" to "ordre de changement de fréquence",
    )

    /** Meaning of an ACARS label (French), or null if the reference table does not list it. */
    fun acarsLabel(label: String): String? {
        ACARS_LABELS[label]?.let { return it }
        if (label.length != 2) return null
        val (a, b) = label[0] to label[1]
        return when {
            (a == '1' || a == '3') && (b.isDigit() || b in 'a'..'z') -> "défini par l'utilisateur"
            a == '4' && (b in 'a'..'l' || b in 'n'..'t' || b in 'v'..'z') -> "défini par l'utilisateur"
            a == '8' && b in '2'..'9' -> "message descendant adressé par l'équipage"
            else -> null
        }
    }

    /** Readable form of a decoded text: line breaks kept, other control characters shown as '·'. */
    fun clean(raw: String): String = buildString {
        // control characters / blanks at both ends (STX, ETX, padding) carry nothing: dropped, not marked
        val s = raw.trim { it.code < 33 || it.code == 127 }
        var i = 0
        while (i < s.length) {
            val c = s[i]
            when {
                c == '\r' && i + 1 < s.length && s[i + 1] == '\n' -> { append('\n'); i++ }
                c == '\r' || c == '\n' -> append('\n')
                c == '\t' -> append(' ')
                c.code < 32 || c.code == 127 -> append('·')
                else -> append(c)
            }
            i++
        }
    }.trim()

    /** True when [b] is mostly printable text (>= 85 % printable ASCII or Latin-1 letters, tab/CR/LF included,
     *  2 bytes or more, so that "OK" counts). */
    fun isText(b: ByteArray): Boolean {
        if (b.size < 2) return false
        val n = b.count { val c = it.toInt() and 0xFF; c in 32..126 || c >= 160 || c == 9 || c == 10 || c == 13 }
        return n >= 0.85 * b.size
    }

    private fun dir(ul: Boolean) = if (ul) "montant (terminal -> satellite)" else "descendant (satellite -> terminal)"

    fun sbdSummary(m: SbdMessage) =
        "SBD ${if (m.ul) "montant" else "descendant"}, ${m.data.size} octets, " +
            if (isText(m.data)) "texte" else "données binaires"

    fun sbdContent(m: SbdMessage, hex: String): String = buildString {
        append("Sens : ${dir(m.ul)}\n")
        if (isText(m.data)) {
            append(textBlock(clean(String(m.data, Charsets.ISO_8859_1))))
        } else {
            append("Données binaires machine à machine (balise, capteur, télémétrie) au format du fabricant : ")
            append("ce n'est pas du texte, il n'y a rien à traduire.")
        }
        append("\nOctets bruts : ").append(hex)
    }

    fun acarsSummary(a: AcarsMessage): String {
        val what = acarsLabel(a.label) ?: "label inconnu"
        return "ACARS ${if (a.ul) "avion -> sol" else "sol -> avion"} : $what" +
            (a.flight?.trim()?.takeIf { it.isNotEmpty() }?.let { ", vol $it" } ?: "") +
            if (a.cont) " (suite au prochain message)" else ""
    }

    fun acarsContent(a: AcarsMessage): String = buildString {
        val label = a.label.replace("\u007f", "?")
        append("Avion (immatriculation) : ${a.reg.ifBlank { "—" }}\n")
        a.flight?.trim()?.takeIf { it.isNotEmpty() }?.let { append("Vol : $it\n") }
        append("Type (label $label) : ${acarsLabel(a.label) ?: "label inconnu"}\n")
        append("Sens : ${if (a.ul) "avion -> sol" else "sol -> avion"}\n")
        a.seq?.let { append("Numéro de message : $it\n") }
        append("Accusé de réception : ${if (a.ack == "NAK") "aucun" else a.ack}   bloc ${a.blockId}   mode ${a.mode}\n")
        append(textBlock(clean(a.text)))
    }

    fun pagerSummary(p: PagerMessage) =
        "Radiomessagerie (${if (p.fmt == 5) "texte" else "numérique"}), ${p.text.length} caractères"

    fun pagerContent(p: PagerMessage) = "Destinataire (RIC) : ${p.ric}   séquence ${p.seq}\n" + textBlock(clean(p.text))

    private fun textBlock(t: String) = if (t.isEmpty()) "Texte : (vide)" else "Texte :\n$t"
}
