// The shapes of the bars-to-pie morph. A bar and a ring slice are both a thick line: straight
// for a bar, bent into an arc for a slice. The morph blends those properties and draws the
// outline of each step, so a shape turns and bends into place and never crosses itself.
// Blending the outline points instead twists every slice in the lower half of the ring.
// Angles are radians, clockwise; y grows downwards.

export interface Shape {
	// The middle of the middle line.
	x: number;
	y: number;
	// How far the line is turned at its middle.
	angle: number;
	length: number;
	thickness: number;
	// 1 / radius of the arc the line follows; 0 is straight.
	bend: number;
	// How far each end bulges out: half the thickness is a round end, 0 a flat one.
	cap: number;
}

// Points per long side and per end.
const SIDE = 28;
const END = 5;

const along = Array.from({ length: SIDE }, (_, i) => i / (SIDE - 1));
// Between the corners, which belong to the long sides.
const between = Array.from({ length: END }, (_, i) => (i + 1) / (END + 1));

// A bar with round ends, `x`/`y` being its top left corner.
export function barShape(x: number, y: number, width: number, height: number): Shape {
	const cap = Math.min(width, height) / 2;
	return {
		x: x + width / 2,
		y: y + height / 2,
		angle: 0,
		length: width - 2 * cap,
		thickness: height,
		bend: 0,
		cap
	};
}

// A slice of a ring around `cx`/`cy`, from angle `from` to `to`, 0 being 12 o'clock.
export function sliceShape(
	cx: number,
	cy: number,
	inner: number,
	outer: number,
	from: number,
	to: number
): Shape {
	const radius = (inner + outer) / 2;
	const middle = (from + to) / 2;
	return {
		x: cx + radius * Math.sin(middle),
		y: cy - radius * Math.cos(middle),
		// The shorter way round, so no shape turns more than half a circle.
		angle: middle > Math.PI ? middle - 2 * Math.PI : middle,
		length: radius * (to - from),
		thickness: outer - inner,
		bend: radius > 0 ? 1 / radius : 0,
		cap: 0
	};
}

export function lerp(a: number, b: number, t: number): number {
	return a + (b - a) * t;
}

function outline(shape: Shape): string {
	const { x, y, angle, length, thickness, bend, cap } = shape;
	const cos = Math.cos(angle);
	const sin = Math.sin(angle);
	// The point `s` along the middle line, `out` towards the outside and `on` further along.
	const at = (s: number, out: number, on = 0): string => {
		const turn = bend * s;
		const px = bend ? Math.sin(turn) / bend : s;
		const py = bend ? (1 - Math.cos(turn)) / bend : 0;
		const lx = px + out * Math.sin(turn) + on * Math.cos(turn);
		const ly = py - out * Math.cos(turn) + on * Math.sin(turn);
		return `${(x + lx * cos - ly * sin).toFixed(2)} ${(y + lx * sin + ly * cos).toFixed(2)}`;
	};
	const half = length / 2;
	const side = thickness / 2;
	const points = [
		...along.map((f) => at(-half + length * f, side)),
		...between.map((f) => at(half, side * Math.cos(Math.PI * f), cap * Math.sin(Math.PI * f))),
		...along.map((f) => at(half - length * f, -side)),
		...between.map((f) => at(-half, -side * Math.cos(Math.PI * f), -cap * Math.sin(Math.PI * f)))
	];
	return `M${points.join('L')}Z`;
}

// The path `t` of the way from shape `a` to shape `b`.
export function morphPath(a: Shape, b: Shape, t: number): string {
	return outline({
		x: lerp(a.x, b.x, t),
		y: lerp(a.y, b.y, t),
		angle: lerp(a.angle, b.angle, t),
		length: lerp(a.length, b.length, t),
		thickness: lerp(a.thickness, b.thickness, t),
		bend: lerp(a.bend, b.bend, t),
		cap: lerp(a.cap, b.cap, t)
	});
}
