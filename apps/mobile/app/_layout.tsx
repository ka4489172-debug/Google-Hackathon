import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';

export default function RootLayout() {
  return (
    <>
      <StatusBar style="light" />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: '#0b3d2e' },
          headerTintColor: '#fff',
          contentStyle: { backgroundColor: '#0f1115' },
        }}
      >
        <Stack.Screen name="index" options={{ title: 'GreenWave' }} />
        <Stack.Screen name="(driver)" options={{ headerShown: false }} />
        <Stack.Screen name="(dispatcher)" options={{ headerShown: false }} />
      </Stack>
    </>
  );
}
