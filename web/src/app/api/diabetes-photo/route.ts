import { profilePhotoResponse } from "../profile-photo";

export function GET() {
  return profilePhotoResponse("glucometer", /glucose|glucometer|blood sugar|insulin|diabet/i);
}
