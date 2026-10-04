// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.hamidi.pocketsdr.ui.theme.Sdr

@Composable
fun ScreenHeader(title: String, trailing: @Composable RowScope.() -> Unit = {}) {
    Row(
        Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 20.dp, bottom = 12.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(title, fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = Sdr.Text)
        Row(verticalAlignment = Alignment.CenterVertically, content = trailing)
    }
}

@Composable
fun StatusChip(text: String, color: Color, background: Color = Sdr.Panel, mono: Boolean = false) {
    Row(
        Modifier.clip(RoundedCornerShape(50)).background(background)
            .padding(horizontal = 12.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(Modifier.size(8.dp).clip(CircleShape).background(color))
        Text(text, fontSize = 13.sp, color = color, fontFamily = if (mono) Sdr.Mono else null)
    }
}

@Composable
fun Panel(
    modifier: Modifier = Modifier,
    contentPadding: Int = 16,
    content: @Composable ColumnScope.() -> Unit,
) {
    Column(
        modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Sdr.Panel)
            .padding(contentPadding.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        content = content,
    )
}

@Composable
fun SectionLabel(text: String, modifier: Modifier = Modifier) {
    Text(
        text.uppercase(), modifier = modifier, fontSize = 12.sp, letterSpacing = 0.8.sp,
        color = Sdr.Muted,
    )
}

@Composable
fun LabeledValue(label: String, value: String, color: Color = Sdr.Text) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(label, fontSize = 12.sp, color = Sdr.Muted)
        Text(value, fontSize = 15.sp, fontFamily = Sdr.Mono, color = color)
    }
}

@Composable
fun ToggleRow(
    label: String,
    hint: String? = null,
    checked: Boolean,
    showDivider: Boolean = true,
    enabled: Boolean = true,
    onChange: (Boolean) -> Unit,
) {
    Column {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 56.dp)
                .clickable(enabled = enabled) { onChange(!checked) },
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f)) {
                Text(label, fontSize = 15.sp, color = if (enabled) Sdr.Text else Sdr.Faint)
                if (hint != null) Text(hint, fontSize = 12.sp, color = Sdr.Muted)
            }
            Spacer(Modifier.width(12.dp))
            Switch(
                checked = checked, onCheckedChange = onChange, enabled = enabled,
                colors = SwitchDefaults.colors(
                    checkedThumbColor = Sdr.OnAmber, checkedTrackColor = Sdr.Amber,
                    uncheckedThumbColor = Sdr.Muted, uncheckedTrackColor = Sdr.Ground,
                    uncheckedBorderColor = Sdr.Border,
                ),
            )
        }
        if (showDivider) HorizontalDivider(color = Sdr.Line)
    }
}

@Composable
fun ValueRow(
    label: String,
    hint: String? = null,
    value: String,
    showDivider: Boolean = true,
    onClick: () -> Unit,
) {
    Column {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 56.dp).clickable(onClick = onClick),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f)) {
                Text(label, fontSize = 15.sp, color = Sdr.Text)
                if (hint != null) Text(hint, fontSize = 12.sp, color = Sdr.Muted)
            }
            Spacer(Modifier.width(12.dp))
            Text(value, fontSize = 14.sp, fontFamily = Sdr.Mono, color = Sdr.Amber)
        }
        if (showDivider) HorizontalDivider(color = Sdr.Line)
    }
}

@Composable
fun Pill(text: String, selected: Boolean, enabled: Boolean = true, onClick: () -> Unit) {
    val shape = RoundedCornerShape(50)
    Box(
        Modifier.heightIn(min = 40.dp).clip(shape)
            .background(if (selected) Sdr.AmberDim else Color.Transparent)
            .border(1.dp, if (selected) Sdr.Amber else Sdr.Border, shape)
            .clickable(enabled = enabled, onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 10.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text, fontSize = 14.sp, fontFamily = Sdr.Mono,
            color = if (selected) Sdr.Amber else Sdr.Muted,
        )
    }
}

@Composable
fun EmptyState(title: String, hint: String) {
    Column(
        Modifier.fillMaxWidth().padding(32.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(title, fontSize = 17.sp, color = Sdr.TextSoft)
        Text(hint, fontSize = 13.sp, color = Sdr.Muted)
    }
}

/** True when the screen is wider than tall (rotation, tablet). */
@Composable
fun isLandscape(): Boolean =
    androidx.compose.ui.platform.LocalConfiguration.current.orientation ==
        android.content.res.Configuration.ORIENTATION_LANDSCAPE
