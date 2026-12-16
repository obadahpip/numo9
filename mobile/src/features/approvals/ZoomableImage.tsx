// Y-02-T25: an attachment image that zooms — pinch (two fingers), double-tap (1× ↔ 2.5×), drag
// when zoomed — with the core PanResponder + Animated (no gesture library). Screen readers get
// "Zoom in" / "Zoom out" actions and the zoom as the value ("250%").
import { useState } from "react";
import {
  Animated,
  PanResponder,
  type AccessibilityActionEvent,
  type GestureResponderEvent,
  type GestureResponderHandlers,
  type LayoutChangeEvent,
} from "react-native";

import { useT } from "@/i18n";
import { useTheme } from "@/ui";

import {
  MIN_SCALE,
  TAP_SLOP,
  clampOffset,
  clampScale,
  isDoubleTap,
  pinchScale,
  spread,
  toggleScale,
  zoomPercent,
  type Point,
} from "./zoom";

export interface ZoomableImageProps {
  uri: string;
  name: string;
  testID?: string;
}

function touchesOf(event: GestureResponderEvent): Point[] {
  return event.nativeEvent.touches.map((touch) => ({ x: touch.pageX, y: touch.pageY }));
}

interface ZoomController {
  scale: Animated.Value;
  offsetX: Animated.Value;
  offsetY: Animated.Value;
  panHandlers: GestureResponderHandlers;
  onLayout: (event: LayoutChangeEvent) => void;
  /** Screen-reader actions: activate (double-tap), zoomIn, zoomOut. */
  onAction: (event: AccessibilityActionEvent) => void;
}

/** The gesture state machine; created once per image (its mutable state stays in here). */
function createZoomController(onZoom: (percent: number) => void): ZoomController {
  const scale = new Animated.Value(MIN_SCALE);
  const offsetX = new Animated.Value(0);
  const offsetY = new Animated.Value(0);
  const state = {
    scale: MIN_SCALE,
    x: 0,
    y: 0,
    baseScale: MIN_SCALE,
    baseX: 0,
    baseY: 0,
    startDistance: 0,
    moved: false,
    lastTapAt: null as number | null,
    width: 0,
    height: 0,
  };
  const apply = (nextScale: number, x: number, y: number) => {
    state.scale = clampScale(nextScale);
    state.x = clampOffset(x, state.width, state.scale);
    state.y = clampOffset(y, state.height, state.scale);
    scale.setValue(state.scale);
    offsetX.setValue(state.x);
    offsetY.setValue(state.y);
  };
  const commit = () => {
    state.baseScale = state.scale;
    state.baseX = state.x;
    state.baseY = state.y;
    onZoom(zoomPercent(state.scale));
  };
  const zoomTo = (next: number) => {
    const reset = next === MIN_SCALE;
    apply(next, reset ? 0 : state.x, reset ? 0 : state.y);
    commit();
  };
  const responder = PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onMoveShouldSetPanResponder: () => true,
    onPanResponderGrant: (event) => {
      state.moved = false;
      state.startDistance = spread(touchesOf(event));
    },
    onPanResponderMove: (event, gesture) => {
      const touches = touchesOf(event);
      if (touches.length >= 2) {
        if (state.startDistance === 0) {
          state.startDistance = spread(touches);
          state.baseScale = state.scale;
        }
        state.moved = true;
        apply(pinchScale(state.baseScale, state.startDistance, spread(touches)), state.x, state.y);
        return;
      }
      if (Math.abs(gesture.dx) > TAP_SLOP || Math.abs(gesture.dy) > TAP_SLOP) state.moved = true;
      if (state.scale > MIN_SCALE) {
        apply(state.scale, state.baseX + gesture.dx, state.baseY + gesture.dy);
      }
    },
    onPanResponderRelease: () => {
      const now = Date.now();
      if (!state.moved) {
        if (isDoubleTap(state.lastTapAt, now)) {
          state.lastTapAt = null;
          zoomTo(toggleScale(state.scale));
          return;
        }
        state.lastTapAt = now;
      }
      commit();
    },
    onPanResponderTerminationRequest: () => false,
  });
  return {
    scale,
    offsetX,
    offsetY,
    panHandlers: responder.panHandlers,
    onLayout: (event) => {
      state.width = event.nativeEvent.layout.width;
      state.height = event.nativeEvent.layout.height;
    },
    onAction: (event) => {
      const action = event.nativeEvent.actionName;
      if (action === "zoomIn") zoomTo(clampScale(state.scale + 0.5));
      if (action === "zoomOut") zoomTo(clampScale(state.scale - 0.5));
      if (action === "activate") zoomTo(toggleScale(state.scale));
    },
  };
}

export function ZoomableImage({ uri, name, testID }: ZoomableImageProps) {
  const theme = useTheme();
  const t = useT("mobileApprovals.attachments");
  const [percent, setPercent] = useState(100);
  const [zoom] = useState(() => createZoomController(setPercent));

  return (
    <Animated.View
      testID={testID}
      onLayout={zoom.onLayout}
      style={{ flex: 1, overflow: "hidden", backgroundColor: theme.colors.surface.muted }}
      accessible
      accessibilityRole="image"
      accessibilityLabel={name}
      accessibilityHint={t("zoomHint")}
      accessibilityValue={{ text: t("zoomValue", { percent }) }}
      accessibilityActions={[
        { name: "activate", label: t(percent > 100 ? "zoomReset" : "zoomDouble") },
        { name: "zoomIn", label: t("zoomIn") },
        { name: "zoomOut", label: t("zoomOut") },
      ]}
      onAccessibilityAction={zoom.onAction}
      {...zoom.panHandlers}
    >
      <Animated.Image
        source={{ uri }}
        resizeMode="contain"
        accessibilityIgnoresInvertColors
        style={{
          flex: 1,
          transform: [
            { translateX: zoom.offsetX },
            { translateY: zoom.offsetY },
            { scale: zoom.scale },
          ],
        }}
      />
    </Animated.View>
  );
}
