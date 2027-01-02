package com.lemmiq.app

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.expandVertically
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.launch

/**
 * LEMMIQ V6.4.0 — Palette 1 (Obsidian + Electric Violet) Rapivo-Inspired Design Tokens & Components.
 */
object V640Colors {
    val Canvas = Color(0xFFF7F7F8)
    val Surface = Color(0xFFFFFFFF)
    val SurfaceSoft = Color(0xFFF4F4F6)
    val Track = Color(0xFFECEEF3)
    val Border = Color(0xFFE4E4E7)
    val BorderStrong = Color(0xFFD4D4D8)
    val Obsidian = Color(0xFF0D0D0F)
    val ObsidianMid = Color(0xFF151521)
    val ObsidianViolet = Color(0xFF211742)
    val Violet = Color(0xFF6C4DFF)
    val VioletSoft = Color(0xFFF2EEFF)
    val VioletLight = Color(0xFFDDD6FE)
    val Cyan = Color(0xFF38BDF8)
    val Ink = Color(0xFF0D0D0F)
    val Muted = Color(0xFF52525B)
    val Green = Color(0xFF16A34A)
    val Red = Color(0xFFDC2626)

    val ObsidianHeroBrush = Brush.linearGradient(
        listOf(Obsidian, ObsidianMid, ObsidianViolet)
    )
}

/**
 * Sleek Rapivo-style recessed segmented tab bar with a smoothly animated sliding active pill.
 */
@Composable
fun V640SlidingSegmentedTabs(
    items: List<String>,
    selectedIndex: Int,
    onSelect: (Int) -> Unit,
    modifier: Modifier = Modifier
) {
    if (items.isEmpty()) return
    val safeIndex = selectedIndex.coerceIn(0, items.lastIndex)
    BoxWithConstraints(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(15.dp))
            .background(V640Colors.Track)
            .border(1.dp, V640Colors.Border, RoundedCornerShape(15.dp))
            .padding(4.dp)
    ) {
        val segWidth = maxWidth / items.size
        val indicatorOffset by animateDpAsState(
            targetValue = segWidth * safeIndex,
            animationSpec = spring(
                dampingRatio = Spring.DampingRatioNoBouncy,
                stiffness = Spring.StiffnessMediumLow
            ),
            label = "v640SegOffset"
        )
        Box(
            modifier = Modifier
                .offset(x = indicatorOffset)
                .width(segWidth)
                .height(38.dp)
                .shadow(2.dp, RoundedCornerShape(11.dp), ambientColor = Color(0x1F0D0D0F), spotColor = Color(0x220D0D0F))
                .clip(RoundedCornerShape(11.dp))
                .background(V640Colors.Surface)
        )
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            items.forEachIndexed { idx, label ->
                val isSelected = idx == safeIndex
                val textColor by animateColorAsState(
                    targetValue = if (isSelected) V640Colors.Ink else V640Colors.Muted,
                    label = "v640SegText"
                )
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .height(38.dp)
                        .clip(RoundedCornerShape(11.dp))
                        .clickable { onSelect(idx) },
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = label,
                        color = textColor,
                        fontSize = 12.sp,
                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.SemiBold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(horizontal = 4.dp)
                    )
                }
            }
        }
    }
}

/**
 * Single-row horizontal sliding pill rail inside a recessed track with active Obsidian pill + auto-scroll.
 */
@Composable
fun V640SlidingPillRail(
    items: List<String>,
    selectedIndex: Int,
    onSelect: (Int) -> Unit,
    modifier: Modifier = Modifier
) {
    if (items.isEmpty()) return
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
    LaunchedEffect(selectedIndex) {
        if (selectedIndex in items.indices) {
            runCatching { listState.animateScrollToItem(selectedIndex) }
        }
    }
    Box(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(V640Colors.Track)
            .border(1.dp, V640Colors.Border, RoundedCornerShape(16.dp))
            .padding(4.dp)
    ) {
        LazyRow(
            state = listState,
            horizontalArrangement = Arrangement.spacedBy(5.dp),
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.fillMaxWidth()
        ) {
            itemsIndexed(items) { idx, label ->
                val isSelected = idx == selectedIndex
                val bg by animateColorAsState(
                    targetValue = if (isSelected) V640Colors.Obsidian else Color.Transparent,
                    label = "v640RailBg"
                )
                val fg by animateColorAsState(
                    targetValue = if (isSelected) Color.White else V640Colors.Muted,
                    label = "v640RailFg"
                )
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(12.dp))
                        .background(bg)
                        .clickable {
                            onSelect(idx)
                            scope.launch { runCatching { listState.animateScrollToItem(idx) } }
                        }
                        .padding(horizontal = 14.dp, vertical = 9.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = label,
                        color = fg,
                        fontSize = 12.5.sp,
                        fontWeight = FontWeight.Bold,
                        maxLines = 1
                    )
                }
            }
        }
    }
}

/**
 * Premium Carbon Obsidian Executive Hero Card with signature Electric Violet bottom edge.
 */
@Composable
fun V640ObsidianHeroCard(
    eyebrow: String,
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(22.dp))
            .background(V640Colors.ObsidianHeroBrush)
            .border(1.dp, Color.White.copy(alpha = 0.12f), RoundedCornerShape(22.dp))
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 18.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Surface(
                color = V640Colors.Violet.copy(alpha = 0.24f),
                shape = RoundedCornerShape(999.dp),
                border = BorderStroke(1.dp, V640Colors.VioletLight.copy(alpha = 0.35f))
            ) {
                Text(
                    text = eyebrow.uppercase(),
                    color = V640Colors.VioletLight,
                    fontSize = 10.sp,
                    fontWeight = FontWeight.ExtraBold,
                    letterSpacing = 0.8.sp,
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                )
            }
            content()
        }
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(3.dp)
                .background(Brush.horizontalGradient(listOf(V640Colors.Violet, V640Colors.Cyan)))
        )
    }
}

/**
 * Crisp white hairline-bordered card matching Rapivo's 20dp surface system.
 */
@Composable
fun V640SleekCard(
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit
) {
    Surface(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(20.dp),
        color = V640Colors.Surface,
        border = BorderStroke(1.dp, V640Colors.Border),
        shadowElevation = 1.dp
    ) {
        Column(content = content)
    }
}

/**
 * High-contrast Obsidian CTA button for premium cards (Packages, Auth, etc.).
 */
@Composable
fun V640ObsidianButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true
) {
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier.height(48.dp),
        shape = RoundedCornerShape(13.dp),
        colors = ButtonDefaults.buttonColors(
            containerColor = V640Colors.Obsidian,
            contentColor = Color.White,
            disabledContainerColor = V640Colors.BorderStrong,
            disabledContentColor = V640Colors.Muted
        )
    ) {
        Text(text, fontWeight = FontWeight.Bold, fontSize = 14.sp)
    }
}

/**
 * LEMMIQ V6.5.0 — Sleek Collapsible Dropdown Card (collapsed by default to keep screens ultra-minimal).
 */
@Composable
fun V650DropdownCard(
    icon: String,
    title: String,
    subtitle: String,
    modifier: Modifier = Modifier,
    badgeText: String? = null,
    badgePositive: Boolean = false,
    initiallyExpanded: Boolean = false,
    content: @Composable ColumnScope.() -> Unit
) {
    var expanded by remember { mutableStateOf(initiallyExpanded) }
    val chevAngle by animateFloatAsState(
        targetValue = if (expanded) 180f else 0f,
        label = "v650Chev"
    )
    V640SleekCard(modifier = modifier) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { expanded = !expanded }
                .padding(horizontal = 14.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Surface(
                color = if (badgePositive) Color(0xFFEAF9F0) else V640Colors.VioletSoft,
                shape = RoundedCornerShape(11.dp),
                modifier = Modifier.size(38.dp)
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Text(
                        text = icon,
                        fontSize = 16.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (badgePositive) V640Colors.Green else V640Colors.Violet
                    )
                }
            }
            Spacer(Modifier.width(11.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    text = title,
                    fontWeight = FontWeight.Bold,
                    fontSize = 14.5.sp,
                    color = V640Colors.Ink,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Text(
                    text = subtitle,
                    fontSize = 11.5.sp,
                    color = V640Colors.Muted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            if (!badgeText.isNullOrBlank()) {
                Surface(
                    shape = RoundedCornerShape(999.dp),
                    color = if (badgePositive) Color(0xFFEAF9F0) else V640Colors.SurfaceSoft,
                    modifier = Modifier.padding(end = 8.dp)
                ) {
                    Text(
                        text = badgeText,
                        color = if (badgePositive) V640Colors.Green else V640Colors.Muted,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.ExtraBold,
                        modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp)
                    )
                }
            }
            Surface(
                shape = CircleShape,
                color = if (expanded) V640Colors.Obsidian else V640Colors.SurfaceSoft,
                modifier = Modifier.size(28.dp)
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Text(
                        text = "▾",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (expanded) Color.White else V640Colors.Muted,
                        modifier = Modifier.rotate(chevAngle)
                    )
                }
            }
        }
        AnimatedVisibility(
            visible = expanded,
            enter = expandVertically(),
            exit = shrinkVertically()
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(start = 14.dp, end = 14.dp, bottom = 14.dp)
            ) {
                HorizontalDivider(color = V640Colors.Border, modifier = Modifier.padding(bottom = 11.dp))
                content()
            }
        }
    }
}
