type Point = number[];

export interface Anchors {
  people: number;
  aspect: number;
  nose?: Point;
  leftEar?: Point;
  rightEar?: Point;
  leftEye?: Point;
  rightEye?: Point;
  leftShoulder?: Point;
  rightShoulder?: Point;
}
