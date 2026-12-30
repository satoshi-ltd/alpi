import { useEffect, useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import Animated, { LinearTransition, useAnimatedStyle, withTiming } from 'react-native-reanimated';
import { Pressable } from '../../components/Pressable';
import { MARK_SIZES } from '../../../../common/agentMarks.mjs';
import { spaceMicro } from '../../../../common/tokens.mjs';
import { motion, radii, space, typeLeading } from '../../theme/tokens';

import { WORKGROUP_SHAPE } from '../../../../common/shapes.mjs';
import { NAME_TEXT, nameColor, nameSize, nameStyle } from '../../theme/name';
import { nameTone } from '../../../../common/name.mjs';
import { Fold } from '../../components/Fold';
import { Icon } from '../../components/Icon';
import { MetaStrip } from '../../components/MetaStrip';
import { EdgeFade } from '../../components/EdgeFade';
import { useShowBack } from '../../hooks/useShowBack';
import { backMargins, CHROME_BTN, PANE_PAD_X, TOGGLE_BLEED, tapSlop } from '../../lib/panes';
import { usePane } from '../../nav/PaneContext';
import { dotShape } from '../../components/dotShape';
import { useTheme } from '../../theme/ThemeContext';
import { ProfileDetails } from './ProfileDetails';
import { HandoffSlot } from '../handoff/HandoffSlot';
import { useCompactHeader } from '../../hooks/useCompactHeader';
import { useReduceMotion } from '../../lib/reduceMotion';

export const HERO_MARK = MARK_SIZES.list;
export const ROW_MARK = MARK_SIZES.header;
export const HERO_GAP = spaceMicro.tight;
const HEADER_MOVE = LinearTransition.duration(motion.duration.base);
export const PILL_H = space.s10;
export const HERO_HEIGHT = space.s1 * 2 + HERO_MARK + HERO_GAP + PILL_H;
const LIFT = HERO_MARK / 2 + HERO_GAP + PILL_H / 2;
export const HEADER_FADE = space.s6;
export const CAPSULE_MAX_W = '36%';

export function headerMenuActions({
  noun = 'profile',
  paused = false,
  autoRead = false,
  onOpenSettings,
  onTogglePause,
  onToggleAutoRead,
  onOpenSkills,
  onOpenMemory,
  onOpenTools,
  onOpenSchedule,
  onRefresh,
  failedJobs = 0,
} = {}) {
  const Noun = noun.charAt(0).toUpperCase() + noun.slice(1);
  const glyph = (name) => <Icon name={name} size="md" />;
  const head = [];
  if (onOpenSettings) {
    head.push({ id: 'settings', label: `${Noun} settings`, icon: glyph('settings'), onPress: onOpenSettings });
  }
  if (onTogglePause) {
    head.push({
      id: 'pause',
      label: `${paused ? 'Resume' : 'Pause'} ${noun}`,
      icon: glyph(paused ? 'play' : 'pause'),
      onPress: onTogglePause,
    });
  }
  if (onToggleAutoRead) {
    head.push({
      id: 'auto-read',
      label: 'Auto-read replies',
      icon: glyph('volume-2'),
      kind: 'switch',
      value: autoRead,
      onValueChange: onToggleAutoRead,
    });
  }
  const brain = [];
  if (onOpenSkills) brain.push({ id: 'skills', label: 'Skills', icon: glyph('sparkle'), onPress: onOpenSkills });
  if (onOpenMemory) brain.push({ id: 'memory', label: 'Memory', icon: glyph('archive'), onPress: onOpenMemory });
  if (onOpenTools) brain.push({ id: 'tools', label: 'Tools', icon: glyph('cpu'), onPress: onOpenTools });
  if (onOpenSchedule) {
    brain.push({
      id: 'schedule',
      label: 'Schedule',
      icon: glyph('clock'),
      ...(failedJobs > 0 ? { detail: `${failedJobs} failed`, detailDanger: true, badge: true } : {}),
      onPress: onOpenSchedule,
    });
  }
  const tail = onRefresh
    ? [{ id: 'refresh', label: 'Refresh thread', icon: glyph('refresh-cw'), onPress: onRefresh }]
    : [];

  const groups = [head, brain, tail].filter((g) => g.length > 0);
  return groups.flatMap((g, i) => (i === 0 ? g : [{ divider: true }, ...g]));
}

function HeaderButton({ label, onPress, anchored = false, children }) {
  const { colors } = useTheme();
  const ref = useRef(null);
  const press = anchored
    ? () => {
        const node = ref.current;
        if (typeof node?.measureInWindow === 'function') {
          node.measureInWindow((x, y, width, height) => onPress({ x, y, width, height }));
        } else {
          onPress(null);
        }
      }
    : onPress;
  return (
    <Pressable
      ref={ref}
      onPress={press}
      hitSlop={tapSlop(CHROME_BTN)}
      accessibilityRole="button"
      accessibilityLabel={label}
      style={({ pressed }) => ({
        width: CHROME_BTN,
        height: CHROME_BTN,
        borderRadius: radii.pill,
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: pressed ? colors.pressed : 'transparent',
      })}
    >
      {children}
    </Pressable>
  );
}

function SessionsTrigger({ onPress }) {
  const { colors } = useTheme();
  return (
    <HeaderButton label="Sessions" onPress={onPress}>
      <Icon name="history" size="md" color={colors.ink2} />
    </HeaderButton>
  );
}

function HeaderName({ kind, accent, paused, showName, title, size, ground = null }) {
  const { colors, fonts, fontScale = 1 } = useTheme();
  if (showName) {
    return (
      <Text {...NAME_TEXT} style={[nameStyle(nameSize(size, fontScale), paused ? colors.ink3 : kind === 'workgroup' ? colors.ink : ground ? nameTone(accent, ground) ?? colors.ink : nameColor(accent, colors)), { flexShrink: 1 }]}>
        {title}
      </Text>
    );
  }
  return (
    <Text numberOfLines={1} style={{ flexShrink: 1, fontFamily: fonts.sans.semibold, fontSize: size, lineHeight: Math.round(size * typeLeading.title), color: colors.ink }}>
      {title}
    </Text>
  );
}

function HeaderFlag({ flag }) {
  const { colors } = useTheme();
  if (!flag) return null;
  return (
    <View
      testID="header-flag"
      accessible
      accessibilityRole="image"
      accessibilityLabel={flag.label}
      style={{ ...dotShape('md'), flexShrink: 0, backgroundColor: flag.tone === 'danger' ? colors.danger : colors.warning }}
    />
  );
}

function MetaLine({ meta }) {
  const { colors, fonts, fontSizes } = useTheme();
  if (!meta) return null;
  if (typeof meta === 'string') {
    return (
      <Text numberOfLines={1} style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, lineHeight: Math.round(fontSizes.xs * typeLeading.meta), color: colors.ink3 }}>
        {meta}
      </Text>
    );
  }
  return <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s2 }}>{meta}</View>;
}

function Disc({ children }) {
  const { colors } = useTheme();
  return (
    <View testID="header-disc" style={{ flexDirection: 'row', alignItems: 'center', borderRadius: radii.pill, backgroundColor: colors.fill, overflow: 'hidden' }}>
      {children}
    </View>
  );
}

function NamePill({ floating = false, lifted = false, pressed = false, height = PILL_H, lead = false, children }) {
  const { colors } = useTheme();
  const fill = pressed ? colors.pressed : colors.fill;
  const inset = (CHROME_BTN - PILL_H) / 2;
  return (
    <View
      testID="header-pill"
      style={{
        minHeight: floating ? CHROME_BTN : height,
        marginVertical: floating ? -inset : 0,
        maxWidth: '100%',
        flexDirection: 'row',
        alignItems: 'center',
        gap: lifted ? space.s1 : space.s2,
        paddingLeft: lifted ? space.s1 : lead ? space.s2 : space.s5,
        paddingRight: lifted ? space.s1 : space.s5,
        borderRadius: radii.pill,
        backgroundColor: floating ? 'transparent' : fill,
      }}
    >
      {floating ? <View pointerEvents="none" style={{ position: 'absolute', top: inset, bottom: inset, left: 0, right: 0, borderRadius: radii.pill, backgroundColor: fill }} /> : null}
      {children}
    </View>
  );
}

function Hero({ floating, lifted, markStyle, pillStyle, kind, title, open, onPress, mark, name, extras, tail = false, compact = false, onFrame }) {
  const ref = useRef(null);
  const [pressed, setPressed] = useState(false);
  const height = compact ? CHROME_BTN : PILL_H;
  const column = { maxWidth: '100%', alignItems: 'center', gap: HERO_GAP };
  if (!onPress) {
    if (compact) return <View onLayout={onFrame} style={{ maxWidth: '100%' }}><NamePill height={height} lead>{mark}{name}{extras}</NamePill></View>;
    return (
      <View onLayout={onFrame} style={column}>
        {mark}
        <NamePill>{name}{extras}</NamePill>
      </View>
    );
  }
  const press = () => {
    const node = ref.current;
    if (typeof node?.measureInWindow === 'function') {
      node.measureInWindow((x, y, width, h) => onPress({ x, y, width, height: h }));
    } else {
      onPress(null);
    }
  };
  const feedback = { onPressIn: () => setPressed(true), onPressOut: () => setPressed(false) };
  const slop = Math.max(0, (CHROME_BTN - height) / 2);
  const markSlop = Math.max(0, (CHROME_BTN - (compact ? ROW_MARK : HERO_MARK)) / 2);
  const markButton = (
    <Pressable testID="hero-mark" onPress={press} {...feedback} hitSlop={markSlop} accessible={false} importantForAccessibility="no-hide-descendants">
      {mark}
    </Pressable>
  );
  const nameButton = (
    <Pressable
      onPress={press}
      {...feedback}
      hitSlop={{ top: slop, bottom: slop, left: compact ? 0 : space.s5, right: tail ? space.s2 : space.s5 }}
      accessibilityRole="button"
      accessibilityLabel={`${title}, ${kind === 'workgroup' ? 'workgroup' : 'profile'} details`}
      accessibilityState={{ expanded: open }}
      style={{ flexShrink: 1, minWidth: floating ? CHROME_BTN : 0, minHeight: floating ? CHROME_BTN : height, alignItems: 'center', justifyContent: 'center' }}
    >
      {name}
    </Pressable>
  );
  if (compact) {
    return (
      <View ref={ref} collapsable={false} onLayout={onFrame} style={{ maxWidth: '100%' }}>
        <NamePill pressed={pressed || open} height={height} lead>{markButton}{nameButton}{extras}</NamePill>
      </View>
    );
  }
  const pill = <NamePill floating={floating} lifted={lifted} pressed={pressed || open}>{nameButton}{extras}</NamePill>;
  return (
    <View ref={ref} collapsable={false} onLayout={onFrame} pointerEvents="box-none" style={column}>
      {floating ? <Animated.View pointerEvents={lifted ? 'none' : 'box-none'} style={markStyle}>{markButton}</Animated.View> : markButton}
      {floating ? <Animated.View pointerEvents="box-none" style={[{ maxWidth: '100%' }, pillStyle]}>{pill}</Animated.View> : pill}
    </View>
  );
}

export function ChatHeader({ floating = false, reading = false, onInset, kind, accent, shape, named = false, paused = false, mark = null, markColor = null, title, meta, details = null, flag = null, onBack, onMore, onPickSession, right, tasks = null, failedJobs = 0 }) {
  const { colors, fontSizes, textScale = 1 } = useTheme();
  const { twoPane, sidebarOpen, toggleSidebar } = usePane();
  const compact = useCompactHeader(textScale);
  const reduceMotion = useReduceMotion();
  const [moving, setMoving] = useState(false);
  const formSeen = useRef(compact);
  const flipped = formSeen.current !== compact;
  useEffect(() => {
    if (formSeen.current === compact) return undefined;
    formSeen.current = compact;
    setMoving(true);
    const t = setTimeout(() => setMoving(false), motion.duration.base * 2);
    return () => clearTimeout(t);
  }, [compact]);
  const showBack = useShowBack(onBack);
  const titleSize = fontSizes.xl;
  const showName = named && typeof accent === 'string' && typeof title === 'string' && title.length > 0;
  const showSidebarToggle = twoPane && !sidebarOpen;
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [detailsAnchor, setDetailsAnchor] = useState(null);
  const [barWidth, setBarWidth] = useState(0);
  const [sideW, setSideW] = useState(0);
  const [heroFrame, setHeroFrame] = useState(null);

  const overlay = floating && !twoPane && !compact;
  const lifted = overlay && reading;
  useEffect(() => { onInset?.(overlay ? HERO_HEIGHT : 0); }, [onInset, overlay]);
  const duration = reduceMotion ? 0 : motion.duration.base;
  const markStyle = useAnimatedStyle(() => ({ opacity: withTiming(lifted ? 0 : 1, { duration }) }));
  const pillStyle = useAnimatedStyle(() => ({ transform: [{ translateY: withTiming(lifted ? -LIFT : 0, { duration }) }] }));

  const markNode = <Fold shape={kind === 'profile' ? shape : WORKGROUP_SHAPE} color={(kind !== 'profile' && markColor) || accent} size={MARK_SIZES.header} seed={title} {...mark} state={paused ? 'paused' : mark?.state} />;
  const backNode = showBack ? (
    <Pressable
      onPress={onBack}
      hitSlop={tapSlop(CHROME_BTN)}
      accessibilityRole="button"
      accessibilityLabel="Back"
      style={({ pressed }) => ({
        width: CHROME_BTN,
        height: CHROME_BTN,
        borderRadius: radii.pill,
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: pressed ? colors.pressed : 'transparent',
        ...(twoPane ? backMargins(!showSidebarToggle) : {}),
      })}
    >
      <Icon name="back" size="md" color={colors.ink} />
    </Pressable>
  ) : null;
  const toggleNode = showSidebarToggle ? (
    <View style={{ marginLeft: -TOGGLE_BLEED }}>
      <HeaderButton label="Show sidebar" onPress={toggleSidebar}>
        <Icon name="panel-left" size="md" color={colors.ink2} />
      </HeaderButton>
    </View>
  ) : null;
  const actionsRow = (withRight) => (
    <View style={{ flexDirection: 'row', alignItems: 'center', flexShrink: 0 }}>
      {withRight && (right || tasks) ? <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s2 }}>{right}{tasks}</View> : null}
      {onPickSession ? <SessionsTrigger onPress={onPickSession} /> : null}
      {onMore ? (
        <HeaderButton anchored label={failedJobs > 0 ? `More, ${failedJobs} ${failedJobs === 1 ? 'job' : 'jobs'} failed` : 'More'} onPress={onMore}>
          <Icon name="more" size="md" color={colors.ink} />
          {failedJobs > 0 ? (
            <View
              testID="failed-jobs-dot"
              style={{ position: 'absolute', top: space.s2, right: space.s2, ...dotShape('md'), backgroundColor: colors.danger }}
            />
          ) : null}
        </HeaderButton>
      ) : null}
    </View>
  );
  const actions = actionsRow(true);

  if (!twoPane) {
    const heroSize = compact ? ROW_MARK : HERO_MARK;
    const heroMark = <Fold shape={kind === 'profile' ? shape : WORKGROUP_SHAPE} color={(kind !== 'profile' && markColor) || accent} size={heroSize} seed={title} {...mark} state={paused ? 'paused' : mark?.state} />;
    const controlsTop = compact ? space.s1 : space.s1 + (HERO_MARK - CHROME_BTN) / 2;
    const hasActions = !!(tasks || onPickSession || onMore);
    const rightRoom = (hasActions ? sideW : 0) + space.s2;
    const leftRoom = (backNode ? CHROME_BTN : 0) + space.s2;
    const tight = barWidth - 2 * (space.s6 + rightRoom) < 144;
    const margins = lifted || compact ? {
      alignSelf: 'stretch',
      marginLeft: lifted && !tight ? rightRoom : leftRoom,
      marginRight: rightRoom,
    } : null;
    return (
      <Animated.View
        testID="chat-header"
        onLayout={overlay ? (e) => setBarWidth(e.nativeEvent.layout.width) : undefined}
        pointerEvents={overlay ? 'box-none' : 'auto'}
        layout={(flipped || moving) && !reduceMotion ? HEADER_MOVE : undefined}
        style={{ alignItems: 'center', paddingHorizontal: space.s6, paddingTop: space.s1, paddingBottom: space.s1, backgroundColor: overlay ? 'transparent' : colors.bg, marginBottom: overlay ? -HERO_HEIGHT : 0, zIndex: 2 }}
      >
        {overlay ? (
          <Animated.View pointerEvents="none" style={[{ position: 'absolute', top: 0, left: 0, right: 0 }, pillStyle]}>
            <View style={{ height: HERO_HEIGHT - space.s3, backgroundColor: colors.bg, opacity: 0.9 }} />
            <View><EdgeFade side="top" color={colors.bg} size={HEADER_FADE} /></View>
          </Animated.View>
        ) : null}
        <View pointerEvents="box-none" testID="header-centre" style={{ maxWidth: '100%', alignItems: 'center', gap: space.s1, ...margins }}>
          <Hero
            floating={overlay}
            lifted={lifted}
            markStyle={markStyle}
            pillStyle={pillStyle}
            kind={kind}
            title={title}
            open={detailsOpen}
            mark={<HandoffSlot track={heroFrame}>{heroMark}</HandoffSlot>}
            onPress={details ? (anchor) => {
              setDetailsAnchor(anchor);
              setDetailsOpen(true);
            } : null}
            name={<HeaderName kind={kind} accent={accent} paused={paused} showName={showName} title={title} size={fontSizes.lg} ground={colors.fill} />}
            extras={<><HeaderFlag flag={flag} />{lifted && !flag && mark?.state === 'working' ? (
              <View accessible accessibilityLabel="Working" style={{ ...dotShape('md'), backgroundColor: colors.ink }} />
            ) : null}{right}</>}
            tail={!!(flag || right)}
            compact={compact}
            onFrame={(e) => {
              const l = e?.nativeEvent?.layout;
              if (l) setHeroFrame(`${l.x}:${l.y}:${l.width}:${l.height}`);
            }}
          />
          {details ? null : <MetaLine meta={meta} />}
        </View>
        {backNode ? <View testID="header-left" style={{ position: 'absolute', left: space.s6, top: controlsTop }}><Disc>{backNode}</Disc></View> : null}
        {hasActions ? (
          <View testID="header-right" onLayout={(e) => setSideW(Math.round(e?.nativeEvent?.layout?.width ?? 0))} style={{ position: 'absolute', right: space.s6, top: controlsTop, maxWidth: CAPSULE_MAX_W }}>
            <Disc>{tasks ? <View testID="header-tasks" style={{ flexShrink: 1, minWidth: 0 }}>{tasks}</View> : null}{actionsRow(false)}</Disc>
          </View>
        ) : null}
        {!overlay ? <View pointerEvents="none" style={{ position: 'absolute', left: 0, right: 0, top: '100%', height: HEADER_FADE }}>
          <EdgeFade side="top" color={colors.bg} size={HEADER_FADE} />
        </View> : null}
        <ProfileDetails open={detailsOpen} anchor={detailsAnchor} onClose={() => setDetailsOpen(false)} name={title} accent={accent} details={details} />
      </Animated.View>
    );
  }

  return (
    <View
      testID="chat-header"
      style={{
        flexDirection: 'row',
        alignItems: 'flex-start',
        gap: space.s4,
        paddingHorizontal: PANE_PAD_X,
        paddingTop: space.s2,
        paddingBottom: space.s3,
        backgroundColor: colors.bg,
      }}
    >
      {toggleNode}
      {backNode}
      <View style={{ flex: 1, minWidth: 0, flexDirection: 'column' }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s5 }}>
          {markNode}
          <View style={{ flex: 1, minWidth: 0, flexDirection: 'row', alignItems: 'center', gap: space.s3 }}>
            <HeaderName kind={kind} accent={accent} paused={paused} showName={showName} title={title} size={titleSize} />
            <HeaderFlag flag={flag} />
          </View>
          {actions}
        </View>
        {meta ? (
          typeof meta === 'string' ? (
            <MetaLine meta={meta} />
          ) : (
            <ScrollView
              horizontal
              directionalLockEnabled
              showsHorizontalScrollIndicator={false}
              style={{ flexGrow: 0 }}
              contentContainerStyle={{ flexDirection: 'row', alignItems: 'center', gap: space.s6 }}
            >
              <MetaStrip>{meta}</MetaStrip>
            </ScrollView>
          )
        ) : null}
      </View>
    </View>
  );
}
