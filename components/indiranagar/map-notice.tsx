export const MapNotice = ({ children }: { children: string }) => (
  <p
    className="text-muted absolute inset-0 flex items-center justify-center text-sm"
    role="status"
  >
    {children}
  </p>
);
