import { Stack } from 'expo-router';

export default function DispatcherLayout() {
  return (
    <Stack
      screenOptions={{
        headerStyle: { backgroundColor: '#0b3d2e' },
        headerTintColor: '#fff',
      }}
    >
      <Stack.Screen name="index" options={{ title: 'Dispatcher' }} />
    </Stack>
  );
}
