type Point = number[];

export interface Anchors {
  people: number;
  aspect: number;
  nose?: Point;
  leftEye?: Point;
  rightEye?: Point;
  leftShoulder?: Point;
  rightShoulder?: Point;
}
