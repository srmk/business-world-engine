import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";

import {
  createChannel,
  createLocation,
  fetchBusinessProfile,
  fetchChannels,
  fetchLocations,
  linkChannelToLocation,
  saveBusinessProfile,
} from "@/api/business";
import { ApiError } from "@/api/client";
import { fetchTeamMembers } from "@/api/team";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";
import type { BusinessLocation, SalesChannel } from "@/types/api";

export function BusinessProfilePage() {
  const { activeTenant, user, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canWriteBusiness = hasPermission("business:write");
  const canWriteLocations = hasPermission("locations:write");
  const canWriteChannels = hasPermission("channels:write");
  const canReadTeam = hasPermission("team:read");

  const profileQuery = useQuery({
    queryKey: ["business", "profile", activeTenant?.id],
    queryFn: fetchBusinessProfile,
  });
  const locationsQuery = useQuery({
    queryKey: ["business", "locations", activeTenant?.id],
    queryFn: fetchLocations,
  });
  const channelsQuery = useQuery({
    queryKey: ["business", "channels", activeTenant?.id],
    queryFn: fetchChannels,
  });
  const teamQuery = useQuery({
    queryKey: ["team", "members", activeTenant?.id],
    queryFn: fetchTeamMembers,
    enabled: canReadTeam,
  });

  // Business profile form state
  const [businessName, setBusinessName] = useState(activeTenant?.name ?? "");
  const [industry, setIndustry] = useState("Apparel & Omnichannel Retail");
  const [country, setCountry] = useState("US");
  const [defaultCurrency, setDefaultCurrency] = useState("USD");
  const [timezone, setTimezone] = useState("America/New_York");
  const [website, setWebsite] = useState("");
  const [adminUserId, setAdminUserId] = useState(user?.id ?? "");
  const [adminName, setAdminName] = useState(user?.full_name ?? "");
  const [adminEmail, setAdminEmail] = useState(user?.email ?? "");
  const [profileSaved, setProfileSaved] = useState(false);

  // Location form state
  const [locCode, setLocCode] = useState("");
  const [locName, setLocName] = useState("");
  const [locType, setLocType] = useState<BusinessLocation["location_type"]>("store");
  const [locCountry, setLocCountry] = useState("US");
  const [locTimezone, setLocTimezone] = useState("America/New_York");
  const [locCity, setLocCity] = useState("");

  // Channel form state
  const [chCode, setChCode] = useState("");
  const [chName, setChName] = useState("");
  const [chType, setChType] = useState<SalesChannel["channel_type"]>("online");
  const [chCurrency, setChCurrency] = useState("USD");

  // Channel-Location linking state
  const [linkChannelId, setLinkChannelId] = useState("");
  const [linkLocationId, setLinkLocationId] = useState("");

  useEffect(() => {
    if (profileQuery.data) {
      const p = profileQuery.data;
      setBusinessName(p.business_name);
      setIndustry(p.industry);
      setCountry(p.country);
      setDefaultCurrency(p.default_currency);
      setTimezone(p.timezone);
      setWebsite(p.website ?? "");
      setAdminUserId(p.administrator_user_id ?? "");
      setAdminName(p.administrator_name ?? "");
      setAdminEmail(p.administrator_email ?? "");
    }
  }, [profileQuery.data]);

  const saveProfileMutation = useMutation({
    mutationFn: saveBusinessProfile,
    onSuccess: (saved) => {
      queryClient.setQueryData(["business", "profile", activeTenant?.id], saved);
      void queryClient.invalidateQueries({ queryKey: ["onboarding", "status"] });
      setProfileSaved(true);
    },
  });

  const createLocationMutation = useMutation({
    mutationFn: createLocation,
    onSuccess: () => {
      setLocCode("");
      setLocName("");
      setLocCity("");
      void queryClient.invalidateQueries({ queryKey: ["business", "locations"] });
      void queryClient.invalidateQueries({ queryKey: ["onboarding", "status"] });
    },
  });

  const createChannelMutation = useMutation({
    mutationFn: createChannel,
    onSuccess: () => {
      setChCode("");
      setChName("");
      void queryClient.invalidateQueries({ queryKey: ["business", "channels"] });
      void queryClient.invalidateQueries({ queryKey: ["onboarding", "status"] });
    },
  });

  const linkMutation = useMutation({
    mutationFn: ({ channelId, locationId }: { channelId: string; locationId: string }) =>
      linkChannelToLocation(channelId, locationId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["business", "channels"] });
      void queryClient.invalidateQueries({ queryKey: ["onboarding", "status"] });
    },
  });

  const handleProfileSubmit = (e: FormEvent) => {
    e.preventDefault();
    setProfileSaved(false);
    saveProfileMutation.mutate({
      business_name: businessName,
      industry,
      country,
      default_currency: defaultCurrency,
      timezone,
      website: website.trim() ? website.trim() : null,
      administrator_user_id: adminUserId || null,
      administrator_name: adminName.trim() || null,
      administrator_email: adminEmail.trim() || null,
    });
  };

  const handleLocationSubmit = (e: FormEvent) => {
    e.preventDefault();
    createLocationMutation.mutate({
      code: locCode,
      name: locName,
      location_type: locType,
      country: locCountry,
      timezone: locTimezone,
      city: locCity.trim() || null,
    });
  };

  const handleChannelSubmit = (e: FormEvent) => {
    e.preventDefault();
    createChannelMutation.mutate({
      code: chCode,
      name: chName,
      channel_type: chType,
      currency: chCurrency,
    });
  };

  const handleLinkSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (linkChannelId && linkLocationId) {
      linkMutation.mutate({ channelId: linkChannelId, locationId: linkLocationId });
    }
  };

  if (profileQuery.isLoading || locationsQuery.isLoading || channelsQuery.isLoading) {
    return <LoadingState label="Loading business configuration" />;
  }

  const loadError = profileQuery.error ?? locationsQuery.error ?? channelsQuery.error;
  if (loadError) {
    return (
      <ErrorState
        title="Unable to load business profile"
        message={loadError instanceof Error ? loadError.message : "Failed to load setup data."}
        correlationId={loadError instanceof ApiError ? loadError.correlationId : null}
        onRetry={() => {
          void profileQuery.refetch();
          void locationsQuery.refetch();
          void channelsQuery.refetch();
        }}
      />
    );
  }

  const locations = locationsQuery.data ?? [];
  const channels = channelsQuery.data ?? [];

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Business Profile & Topology</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Define your retailer identity, stores, warehouses, and omnichannel sales channels.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Retailer Business Profile</CardTitle>
          <CardDescription>
            Core legal, currency, timezone, and primary administrator metadata.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleProfileSubmit} className="space-y-4">
            {saveProfileMutation.error ? (
              <ErrorState
                title="Failed to save business profile"
                message={
                  saveProfileMutation.error instanceof Error
                    ? saveProfileMutation.error.message
                    : "Validation error."
                }
                correlationId={
                  saveProfileMutation.error instanceof ApiError
                    ? saveProfileMutation.error.correlationId
                    : null
                }
              />
            ) : null}

            {profileSaved ? (
              <Alert>
                <AlertTitle>Business Profile Saved</AlertTitle>
                <AlertDescription>
                  Retailer profile settings have been saved for {businessName}.
                </AlertDescription>
              </Alert>
            ) : null}

            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="bp-name">Business Name</Label>
                <Input
                  id="bp-name"
                  required
                  disabled={!canWriteBusiness}
                  value={businessName}
                  onChange={(e) => setBusinessName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bp-industry">Industry</Label>
                <Input
                  id="bp-industry"
                  required
                  disabled={!canWriteBusiness}
                  value={industry}
                  onChange={(e) => setIndustry(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bp-country">Country (ISO-2)</Label>
                <Input
                  id="bp-country"
                  required
                  maxLength={2}
                  disabled={!canWriteBusiness}
                  value={country}
                  onChange={(e) => setCountry(e.target.value.toUpperCase())}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bp-currency">Default Currency (ISO-3)</Label>
                <Input
                  id="bp-currency"
                  required
                  maxLength={3}
                  disabled={!canWriteBusiness}
                  value={defaultCurrency}
                  onChange={(e) => setDefaultCurrency(e.target.value.toUpperCase())}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bp-timezone">Timezone (IANA)</Label>
                <Input
                  id="bp-timezone"
                  required
                  disabled={!canWriteBusiness}
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  placeholder="America/New_York"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bp-website">Website</Label>
                <Input
                  id="bp-website"
                  type="url"
                  disabled={!canWriteBusiness}
                  value={website}
                  onChange={(e) => setWebsite(e.target.value)}
                  placeholder="https://retailer.example"
                />
              </div>
              {teamQuery.data && teamQuery.data.length > 0 ? (
                <div className="space-y-1.5">
                  <Label htmlFor="bp-admin-user">Primary Administrator</Label>
                  <Select
                    id="bp-admin-user"
                    disabled={!canWriteBusiness}
                    value={adminUserId}
                    onChange={(e) => {
                      const selectedId = e.target.value;
                      setAdminUserId(selectedId);
                      const member = teamQuery.data?.find((m) => m.user_id === selectedId);
                      if (member) {
                        setAdminName(member.full_name);
                        setAdminEmail(member.email);
                      }
                    }}
                  >
                    {teamQuery.data.map((member) => (
                      <option key={member.user_id} value={member.user_id}>
                        {member.full_name} ({member.email})
                      </option>
                    ))}
                  </Select>
                </div>
              ) : null}
              <div className="space-y-1.5">
                <Label htmlFor="bp-admin-name">Administrator Name</Label>
                <Input
                  id="bp-admin-name"
                  disabled={!canWriteBusiness}
                  value={adminName}
                  onChange={(e) => setAdminName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bp-admin-email">Administrator Email</Label>
                <Input
                  id="bp-admin-email"
                  type="email"
                  disabled={!canWriteBusiness}
                  value={adminEmail}
                  onChange={(e) => setAdminEmail(e.target.value)}
                />
              </div>
            </div>

            {canWriteBusiness ? (
              <Button type="submit" disabled={saveProfileMutation.isPending}>
                {saveProfileMutation.isPending ? "Saving..." : "Save Business Profile"}
              </Button>
            ) : null}
          </form>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Locations (Stores & Warehouses)</CardTitle>
            <CardDescription>Physical inventory nodes used in omnichannel fulfillment.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {locations.length === 0 ? (
              <EmptyState
                title="No locations configured"
                description="Add at least one store or warehouse location."
              />
            ) : (
              <div className="divide-y rounded-md border">
                {locations.map((loc) => (
                  <div key={loc.id} className="flex items-center justify-between p-3 text-sm">
                    <div>
                      <p className="font-medium">
                        {loc.name}{" "}
                        <span className="font-mono text-xs text-muted-foreground">({loc.code})</span>
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {loc.city ? `${loc.city}, ` : ""}
                        {loc.country} • {loc.timezone}
                      </p>
                    </div>
                    <Badge variant="outline">{loc.location_type}</Badge>
                  </div>
                ))}
              </div>
            )}

            {canWriteLocations ? (
              <form onSubmit={handleLocationSubmit} className="space-y-3 border-t pt-4">
                <p className="text-sm font-medium">Add Location</p>
                {createLocationMutation.error ? (
                  <ErrorState
                    title="Could not add location"
                    message={
                      createLocationMutation.error instanceof Error
                        ? createLocationMutation.error.message
                        : "Error creating location."
                    }
                  />
                ) : null}
                <div className="grid gap-2 sm:grid-cols-2">
                  <Input
                    required
                    placeholder="Code (e.g. NYC-01)"
                    value={locCode}
                    onChange={(e) => setLocCode(e.target.value)}
                  />
                  <Input
                    required
                    placeholder="Location Name"
                    value={locName}
                    onChange={(e) => setLocName(e.target.value)}
                  />
                  <Select
                    value={locType}
                    onChange={(e) =>
                      setLocType(e.target.value as BusinessLocation["location_type"])
                    }
                  >
                    <option value="store">Store</option>
                    <option value="warehouse">Warehouse</option>
                    <option value="fulfillment_center">Fulfillment Center</option>
                  </Select>
                  <Input
                    placeholder="City (optional)"
                    value={locCity}
                    onChange={(e) => setLocCity(e.target.value)}
                  />
                  <Input
                    required
                    maxLength={2}
                    placeholder="Country (US)"
                    value={locCountry}
                    onChange={(e) => setLocCountry(e.target.value.toUpperCase())}
                  />
                  <Input
                    required
                    placeholder="Timezone"
                    value={locTimezone}
                    onChange={(e) => setLocTimezone(e.target.value)}
                  />
                </div>
                <Button type="submit" size="sm" disabled={createLocationMutation.isPending}>
                  {createLocationMutation.isPending ? "Adding..." : "Add Location"}
                </Button>
              </form>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Sales Channels</CardTitle>
            <CardDescription>Online storefronts, POS registers, and marketplaces.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {channels.length === 0 ? (
              <EmptyState
                title="No sales channels configured"
                description="Add an online channel or physical POS channel."
              />
            ) : (
              <div className="divide-y rounded-md border">
                {channels.map((ch) => (
                  <div key={ch.id} className="flex items-center justify-between p-3 text-sm">
                    <div>
                      <p className="font-medium">
                        {ch.name}{" "}
                        <span className="font-mono text-xs text-muted-foreground">({ch.code})</span>
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {ch.currency} • {ch.linked_location_ids.length} linked location(s)
                      </p>
                    </div>
                    <Badge variant="outline">{ch.channel_type}</Badge>
                  </div>
                ))}
              </div>
            )}

            {canWriteChannels ? (
              <>
                <form onSubmit={handleChannelSubmit} className="space-y-3 border-t pt-4">
                  <p className="text-sm font-medium">Add Sales Channel</p>
                  {createChannelMutation.error ? (
                    <ErrorState
                      title="Could not add channel"
                      message={
                        createChannelMutation.error instanceof Error
                          ? createChannelMutation.error.message
                          : "Error creating channel."
                      }
                    />
                  ) : null}
                  <div className="grid gap-2 sm:grid-cols-2">
                    <Input
                      required
                      placeholder="Code (e.g. WEB-US)"
                      value={chCode}
                      onChange={(e) => setChCode(e.target.value)}
                    />
                    <Input
                      required
                      placeholder="Channel Name"
                      value={chName}
                      onChange={(e) => setChName(e.target.value)}
                    />
                    <Select
                      value={chType}
                      onChange={(e) => setChType(e.target.value as SalesChannel["channel_type"])}
                    >
                      <option value="online">Online</option>
                      <option value="pos">POS</option>
                      <option value="marketplace">Marketplace</option>
                    </Select>
                    <Input
                      required
                      maxLength={3}
                      placeholder="Currency (USD)"
                      value={chCurrency}
                      onChange={(e) => setChCurrency(e.target.value.toUpperCase())}
                    />
                  </div>
                  <Button type="submit" size="sm" disabled={createChannelMutation.isPending}>
                    {createChannelMutation.isPending ? "Adding..." : "Add Channel"}
                  </Button>
                </form>

                {channels.length > 0 && locations.length > 0 ? (
                  <form onSubmit={handleLinkSubmit} className="space-y-3 border-t pt-4">
                    <p className="text-sm font-medium">Link Channel to Location</p>
                    <div className="grid gap-2 sm:grid-cols-2">
                      <Select
                        value={linkChannelId}
                        onChange={(e) => setLinkChannelId(e.target.value)}
                      >
                        <option value="">Select channel...</option>
                        {channels.map((ch) => (
                          <option key={ch.id} value={ch.id}>
                            {ch.name}
                          </option>
                        ))}
                      </Select>
                      <Select
                        value={linkLocationId}
                        onChange={(e) => setLinkLocationId(e.target.value)}
                      >
                        <option value="">Select location...</option>
                        {locations.map((loc) => (
                          <option key={loc.id} value={loc.id}>
                            {loc.name}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <Button
                      type="submit"
                      variant="outline"
                      size="sm"
                      disabled={!linkChannelId || !linkLocationId || linkMutation.isPending}
                    >
                      {linkMutation.isPending ? "Linking..." : "Link Channel & Location"}
                    </Button>
                  </form>
                ) : null}
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
