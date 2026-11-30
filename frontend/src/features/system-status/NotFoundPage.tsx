import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function NotFoundPage() {
  return (
    <Card className="mx-auto mt-8 max-w-lg">
      <CardHeader>
        <CardTitle>404 — Page Not Found</CardTitle>
        <CardDescription>
          The requested route does not exist in Business World Engine.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Link to="/">
          <Button size="sm">Go to System Status</Button>
        </Link>
      </CardContent>
    </Card>
  );
}
