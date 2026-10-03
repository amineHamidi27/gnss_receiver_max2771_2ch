# Plan de diagnostic — « pas de vrai signal GNSS »

**Symptôme observé** : l'acquisition rapporte des `SIGNAL FOUND` avec
Doppler **toujours = -5000.0 Hz** (borne de recherche), C/N0 collé au seuil
(~34 trouvé / ~29 perdu), aucun tracking durable, aucune nav décodée.
→ Hypothèse de départ : **le récepteur acquiert du bruit, pas du signal.**

Principe : on bissecte des couches **du moins cher au plus profond**.
Chaque étape a un critère OK / FAUTE et un branchement. On s'arrête à la
première faute trouvée.

---

## Étape 0 — Préparer la mesure (référence)

- [ ] Noter la config du logiciel SDR : **fréquence d'échantillonnage**,
      **IF supposée**, **bande** (L1/L5/E5b/B2…), format d'échantillon
      (1/2 bits, I ou I/Q).
- [ ] Lancer une capture de log « état actuel » (antenne branchée) pour
      comparaison.

---

## Étape 1 — TEST DÉCISIF : antenne débranchée (5 min)

Le test qui sépare « problème RF/antenne » de « problème config/horloge ».

- [ ] **Débrancher complètement l'antenne** (SMA J1).
- [ ] Relancer exactement la même acquisition.

| Résultat | Conclusion | Aller à |
|----------|-----------|---------|
| **Même** motif (FOUND ~34, Doppler -5000, perdu aussitôt) | C'est du **bruit interne** : l'antenne/RF n'apporte rien OU la config Doppler est dégénérée | Étape 2 |
| Plus aucun `SIGNAL FOUND` du tout | Le bruit venait de l'antenne/ambiant ; le seuil est juste trop bas — mais pas encore de vrai signal | Étape 3 |
| Dopplers **variés** apparaissent avec antenne, disparaissent sans | Tu avais peut-être déjà du vrai signal partiel | Étape 6 |

> Le cas le plus probable est la 1ʳᵉ ligne : un Doppler figé à -5000 ne dépend
> pas de l'antenne → ça pointe vers la **config/horloge** autant que le RF.

---

## Étape 2 — Cohérence config SDR ↔ horloge réelle

Un Doppler clampé à -5000 sur tout = axe fréquence faux = sample-rate / IF
supposés ≠ réalité matérielle.

- [ ] Mesurer **DCLK** (sortie données MAX2771 → IFCLK du FX2) à l'oscillo /
      fréquencemètre. Noter la fréquence.
- [ ] Mesurer le **TCXO 24 MHz** (PLL_CLK). Doit être ~24.000 MHz stable.
- [ ] Comparer DCLK mesuré ↔ sample-rate déclaré dans le logiciel SDR.

| Résultat | Conclusion | Aller à |
|----------|-----------|---------|
| DCLK ≠ sample-rate logiciel | **Mismatch de config** : corriger le sample-rate/IF dans le SDR | retester Étape 1 |
| TCXO absent / instable | Référence morte → MAX2771 ne peut pas fonctionner | Étape 4 (alim/RF) |
| Tout cohérent | Config OK, problème ailleurs | Étape 3 |

---

## Étape 3 — Biais d'antenne (cause n°1 « 0 satellite »)

Une antenne GPS **active** a besoin d'une tension DC remontée par le coax
(via FB1/FB2 sur le schéma).

- [ ] Antenne débranchée, mesurer la tension DC au **point chaud du SMA J1**
      (multimètre). Attendu : ~3.3 V ou 5 V.
- [ ] Vérifier que l'antenne utilisée est bien **active** et compatible bande.
- [ ] Vérifier le câble (pas de court / coupure) : continuité + pas de 0 V.

| Résultat | Conclusion | Aller à |
|----------|-----------|---------|
| Pas de tension de bias | Antenne active non alimentée → **sourde** | corriger câblage bias, retester |
| Bias OK | RF d'alim OK | Étape 4 |

---

## Étape 4 — Front-end MAX2771 vivant (firmware)

On valide que la puce répond et est bien configurée. (SPI confirmé correct :
CSN_A/CSN_B/SCLK/SDATA sur PD0–PD3.)

- [ ] `VR_REG_READ` (0x41) sur chaque canal → comparer aux `default_settings`
      de `max2771.c`. Doit **correspondre**, pas 0x00000000 ni 0xFFFFFFFF.
- [ ] `VR_STAT` (0x40) → lire les bits **LOCK** (octet 3 = ch1/A, octet 4 =
      ch2/B, **corrigé** dans le firmware). PLL doit être locké.

| Résultat | Conclusion | Aller à |
|----------|-----------|---------|
| Relecture = 0xFF / 0x00 | SPI ou alim MAX2771 KO | vérifier alim VCC, CSN, niveaux |
| Relecture OK mais LOCK = 0 | PLL ne verrouille pas → horloge réf (Étape 2) | Étape 2 |
| Registres OK + LOCK = 1 | Front-end sain | Étape 5 |

---

## Étape 5 — Intégrité du flux de données USB

- [ ] `VR_START` (0x44) puis lire l'**EP6 bulk**. Mesurer le **débit** :
      non nul, continu.
- [ ] Vérifier que les octets ne sont **pas figés** (pas tout 0x00, tout 0xFF,
      ni motif périodique).
- [ ] Histogramme des échantillons : doit ressembler à du **bruit gaussien**
      centré, l'AGC occupant les niveaux du quantificateur.
- [ ] FFT : plancher de bruit RF visible, pas une raie unique (= interférence),
      pas un spectre parfaitement plat (= ADC déconnecté).

| Résultat | Conclusion | Aller à |
|----------|-----------|---------|
| Flux vide / figé | Pas d'échantillons → DCLK absent (Étape 2) ou FIFO mal configuré | Étape 2 |
| Histogramme saturé / collé | Saturation ou DC offset → réglage gain/AGC | revoir registres MAX2771 |
| Bruit gaussien sain | Chaîne OK jusqu'à l'ADC | Étape 6 |

---

## Étape 6 — Preuve finale : vrai signal en vue ciel

- [ ] Antenne active alimentée, **placée dehors / vue ciel dégagée**.
- [ ] Relancer l'acquisition. Critères d'un VRAI signal :
  - Dopplers **variés et réalistes** par SV (≈ ±5 kHz, différents), **pas** -5000 figé.
  - Quelques signaux **restent FOUND** et passent en **tracking**.
  - C/N0 **monte** et se stabilise (> 35–40 dB-Hz), ne retombe pas en 1 s.
  - À terme : décodage du message de **navigation** (cf. `.pocket_navdata.csv`).

| Résultat | Conclusion |
|----------|-----------|
| Dopplers variés + tracking stable + C/N0 qui monte | ✅ **Signal utile confirmé** |
| Toujours -5000 figé en vue ciel | Revenir Étape 2 (config/horloge) en priorité |

---

## Récapitulatif de l'arbre

```
Étape 1 (antenne débranchée)
 ├─ même motif ─────────► Étape 2 (config/horloge)
 │                          ├─ mismatch ─► corriger sample-rate
 │                          ├─ TCXO mort ► Étape 4
 │                          └─ OK ───────► Étape 3 (bias antenne)
 │                                           ├─ pas de bias ─► corriger
 │                                           └─ OK ─────────► Étape 4 (MAX2771)
 │                                                              ├─ regs KO ─► SPI/alim
 │                                                              ├─ lock KO ─► Étape 2
 │                                                              └─ OK ─────► Étape 5 (flux USB)
 │                                                                            └─ OK ─► Étape 6
 └─ plus rien sans antenne ► Étape 3
```

**Hypothèse la plus probable au vu des logs** : Doppler figé à -5000 →
**Étape 2 (mismatch config/horloge)** et/ou **Étape 3 (biais antenne)**.
Commence par l'Étape 1, elle oriente tout le reste.
